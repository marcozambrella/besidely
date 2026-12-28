// Quello che nei luoghi cambia piano mentre si studia: la luce del giorno, il cielo, i lampioni.
import { useEffect, useLayoutEffect, useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import {
  BufferGeometry,
  Color,
  DataTexture,
  Float32BufferAttribute,
  LinearFilter,
  MathUtils,
  SRGBColorSpace,
} from 'three'
import type {
  DirectionalLight,
  HemisphereLight,
  Mesh,
  MeshStandardMaterial,
  Object3D,
  PointsMaterial,
  Vector3,
} from 'three'
import { Animali } from './Animali.tsx'
import { luceDelle } from './ore.ts'
import type { Giornata, Luce } from './ore.ts'
import { useCalma } from './schermo.ts'
import { orologio } from './vento.ts'

const SVELTA = 0.04 // quanto cammina l'ora in un secondo, se qualcuno la sposta di colpo: dal giorno alla sera 25 secondi
const RIGHE = 32 // punti della sfumatura del cielo
const STELLE = 90
const LATO_OMBRE = 1024

// ---------- La luce ----------

/** I materiali che cambiano con l'ora. I nomi li dà modelli3d/crea_monumenti.py. */
type Accesi = {
  volta: MeshStandardMaterial | null
  luogo: MeshStandardMaterial[]
  lampioni: MeshStandardMaterial[]
  finestre: MeshStandardMaterial[]
}

function trovaAccesi(scena: Object3D): Accesi {
  const accesi: Accesi = { volta: null, luogo: [], lampioni: [], finestre: [] }
  scena.traverse((nodo) => {
    const materiale = (nodo as Mesh).material as MeshStandardMaterial | undefined
    if (materiale === undefined) {
      return
    }
    if (materiale.name === 'cielo') {
      accesi.volta = materiale
    } else if (materiale.name === 'a_colori' && materiale.emissiveMap !== null) {
      accesi.luogo.push(materiale)
    } else if (materiale.name.startsWith('finestre_')) {
      accesi.finestre.push(materiale)
    } else if (materiale.name === '#FFF2CF') {
      accesi.lampioni.push(materiale)
    }
  })
  return accesi
}

function accendi(accesi: Accesi, lampade: number) {
  for (const materiale of accesi.luogo) {
    materiale.emissiveIntensity = lampade // il chiarore per terra e sui muri, già dipinto
  }
  for (const materiale of accesi.lampioni) {
    materiale.emissiveIntensity = 0.4 + lampade
  }
  for (const materiale of accesi.finestre) {
    // un gruppo dopo l'altro: finestre_1 per prime
    const gruppo = Number(materiale.name.at(-1))
    materiale.emissiveIntensity = MathUtils.clamp((lampade - 0.2 * gruppo) * 5, 0, 1)
  }
}

/** Il cielo è una striscia di colori, tirata sulla volta come quella che c'era nel file. */
function creaCielo(volta: MeshStandardMaterial): DataTexture {
  const striscia = new DataTexture(new Uint8Array(RIGHE * 4), 1, RIGHE)
  striscia.colorSpace = SRGBColorSpace
  striscia.minFilter = LinearFilter
  striscia.magFilter = LinearFilter
  if (volta.emissiveMap !== null) {
    striscia.offset.copy(volta.emissiveMap.offset)
    striscia.repeat.copy(volta.emissiveMap.repeat)
  }
  volta.emissiveMap = striscia
  return striscia
}

function dipingiCielo(striscia: DataTexture, volta: Color[]) {
  const punti = striscia.image.data as Uint8Array
  const colore = new Color()
  for (let riga = 0; riga < RIGHE; riga++) {
    const posto = (riga / (RIGHE - 1)) * (volta.length - 1)
    const sotto = Math.min(Math.floor(posto), volta.length - 2)
    colore.lerpColors(volta[sotto], volta[sotto + 1], posto - sotto).convertLinearToSRGB()
    // nel file la prima riga è quella in alto
    const inizio = (RIGHE - 1 - riga) * 4
    punti[inizio] = Math.round(colore.r * 255)
    punti[inizio + 1] = Math.round(colore.g * 255)
    punti[inizio + 2] = Math.round(colore.b * 255)
    punti[inizio + 3] = 255
  }
  striscia.needsUpdate = true
}

/** Le stelle: puntini sulla volta, in alto. Si vedono solo di sera. */
function creaStelle(): BufferGeometry {
  const punti = []
  for (let numero = 0; numero < STELLE; numero++) {
    // sparse, ma sempre le stesse: sono i numeri della sezione aurea
    const giro = MathUtils.degToRad(-75 + 150 * ((numero * 0.618) % 1))
    const alto = 9 + 45 * ((numero * 0.7549) % 1)
    punti.push(80 * Math.sin(giro), alto, 10 - 80 * Math.cos(giro))
  }
  const forma = new BufferGeometry()
  forma.setAttribute('position', new Float32BufferAttribute(punti, 3))
  return forma
}

interface Proprieta {
  scena: Object3D
  giornata: Giornata
  ora: number | undefined // 0 giorno, 0.5 tramonto, 1 sera
  sole: Vector3
  centro: Vector3
  quale: string
}

/** Le luci, il cielo e gli animali di un luogo, all'ora che gli si dice. Se l'ora cambia, ci arriva piano. */
export function Ambiente({ scena, giornata, ora, sole, centro, quale }: Proprieta) {
  const richiesta = ora ?? giornata.solita
  const fermo = useCalma()
  const sfondo = useRef<Color>(null)
  const daSopra = useRef<HemisphereLight>(null)
  const daDavanti = useRef<DirectionalLight>(null)
  const luciDelleStelle = useRef<PointsMaterial>(null)
  const adesso = useRef(richiesta)
  const accesi = useMemo(() => trovaAccesi(scena), [scena])
  const striscia = useMemo(() => (accesi.volta === null ? null : creaCielo(accesi.volta)), [accesi])
  const stelle = useMemo(() => creaStelle(), [])
  useEffect(() => () => striscia?.dispose(), [striscia])
  useEffect(() => () => stelle.dispose(), [stelle])

  function mostra(luce: Luce) {
    sfondo.current!.copy(luce.volta[0])
    daSopra.current!.color.copy(luce.cielo)
    daSopra.current!.groundColor.copy(luce.terra)
    daSopra.current!.intensity = luce.forzaCielo
    daDavanti.current!.color.copy(luce.sole)
    daDavanti.current!.intensity = luce.forzaSole
    luciDelleStelle.current!.opacity = MathUtils.smoothstep(luce.lampade, 0.5, 1)
    accendi(accesi, luce.lampade)
    if (striscia !== null) {
      dipingiCielo(striscia, luce.volta)
    }
  }

  // prima ancora del primo fotogramma, e di nuovo se cambia il luogo
  useLayoutEffect(() => {
    daDavanti.current!.target.position.copy(centro)
    daDavanti.current!.target.updateMatrixWorld()
    mostra(luceDelle(adesso.current, giornata.momenti))
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [scena, giornata, striscia])

  useFrame((stato, passo) => {
    orologio.value = fermo ? 0 : stato.clock.elapsedTime
    if (adesso.current === richiesta) {
      return
    }
    const strada = SVELTA * passo
    const manca = richiesta - adesso.current
    if (Math.abs(manca) <= strada || fermo) {
      adesso.current = richiesta
    } else {
      adesso.current += Math.sign(manca) * strada
    }
    mostra(luceDelle(adesso.current, giornata.momenti))
  })

  return (
    <>
      <color ref={sfondo} attach="background" />
      <hemisphereLight ref={daSopra} />
      <directionalLight
        ref={daDavanti}
        position={sole}
        castShadow
        shadow-mapSize={[LATO_OMBRE, LATO_OMBRE]}
        shadow-camera-left={-5}
        shadow-camera-right={5}
        shadow-camera-top={5}
        shadow-camera-bottom={-5}
        shadow-normalBias={0.03}
      />
      <points geometry={stelle} dispose={null}>
        <pointsMaterial
          ref={luciDelleStelle}
          color="#FFF6DC"
          size={2}
          sizeAttenuation={false}
          transparent
          depthWrite={false}
        />
      </points>
      <Animali quale={quale} ora={adesso} />
    </>
  )
}

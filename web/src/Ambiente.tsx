// Quello che nei luoghi e nella home cambia piano: la luce del giorno, il cielo, i lampioni, le nuvole.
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
import { Nuvole } from './Nuvole.tsx'
import { Piccioni } from './Piccioni.tsx'
import { GIORNATE, luceDelle } from './ore.ts'
import type { Luce, Tappa } from './ore.ts'
import { useCalma } from './schermo.ts'
import { orologio } from './vento.ts'

const UN_PASSO = 1 / 3600 // l'ora avanza una volta al secondo: di meno non si vedrebbe
const RIGHE = 32 // punti della sfumatura del cielo
const STELLE = 90
// quanto è lontano il cielo, e dove sta il suo centro. La città della home è più profonda dei luoghi
const VOLTA = { raggio: 80, centro: 10 }
const VOLTA_DI_CASA = { raggio: 92, centro: 30 }
const LATO_OMBRE = 1024

// ---------- La luce ----------

/** I materiali che cambiano con l'ora. I nomi li dà modelli3d/crea_monumenti.py. */
type Accesi = {
  volte: MeshStandardMaterial[] // il cielo, e quello che si vede dalle finestre delle stanze
  luogo: MeshStandardMaterial[]
  lampioni: MeshStandardMaterial[]
  finestre: MeshStandardMaterial[]
  colline: MeshStandardMaterial[]
}

// quelle fuori dalla finestra del salotto: sono accese da sole, quindi la notte vanno spente
const COLLINE = ['#8CC27A', '#7DB870', '#A6D48C']

function trovaAccesi(scena: Object3D): Accesi {
  const accesi: Accesi = { volte: [], luogo: [], lampioni: [], finestre: [], colline: [] }
  scena.traverse((nodo) => {
    const materiale = (nodo as Mesh).material as MeshStandardMaterial | undefined
    if (materiale === undefined) {
      return
    }
    if (materiale.name.startsWith('cielo')) {
      accesi.volte.push(materiale)
    } else if (materiale.name === 'a_colori' && materiale.emissiveMap !== null) {
      accesi.luogo.push(materiale)
    } else if (materiale.name.startsWith('finestre_')) {
      accesi.finestre.push(materiale)
    } else if (materiale.name === '#FFF2CF') {
      accesi.lampioni.push(materiale)
    } else if (COLLINE.includes(materiale.name)) {
      accesi.colline.push(materiale)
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
  for (const materiale of accesi.colline) {
    materiale.emissiveIntensity = 0.9 - 0.75 * lampade
    materiale.color.set(materiale.name).multiplyScalar(1 - 0.8 * lampade) // le lampade della stanza non arrivano fuori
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
  return striscia
}

/** Non lo fa creaCielo: React può chiamarla due volte, e sul cielo resterebbe la striscia mai dipinta, che è nera. */
function montaCielo(volte: MeshStandardMaterial[], strisce: DataTexture[]) {
  for (let numero = 0; numero < volte.length; numero++) {
    volte[numero].emissiveMap = strisce[numero]
  }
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
function creaStelle({ raggio, centro }: { raggio: number; centro: number }): BufferGeometry {
  const punti = []
  for (let numero = 0; numero < STELLE; numero++) {
    // sparse, ma sempre le stesse: sono i numeri della sezione aurea
    const giro = MathUtils.degToRad(-75 + 150 * ((numero * 0.618) % 1))
    const alto = 9 + 45 * ((numero * 0.7549) % 1)
    punti.push(raggio * Math.sin(giro), alto, centro - raggio * Math.cos(giro))
  }
  const forma = new BufferGeometry()
  forma.setAttribute('position', new Float32BufferAttribute(punti, 3))
  return forma
}

interface Proprieta {
  scena: Object3D
  cheOra: () => number // da 0 a 1
  tappe?: Tappa[] // se non è l'orologio delle stanze
  sole: Vector3
  centro: Vector3
  quale: string
}

/** Le luci, il cielo e gli animali di un luogo. L'ora cambia anche con "Less motion": va troppo piano per dare fastidio. */
export function Ambiente({ scena, cheOra, tappe, sole, centro, quale }: Proprieta) {
  const giornata = GIORNATE[quale]
  const fermo = useCalma()
  const sfondo = useRef<Color>(null)
  const daSopra = useRef<HemisphereLight>(null)
  const daDavanti = useRef<DirectionalLight>(null)
  const luciDelleStelle = useRef<PointsMaterial>(null)
  const lampade = useRef(0) // quanto sono accese adesso: lo guardano anche gli animali
  const mostrata = useRef(0)
  const accesi = useMemo(() => trovaAccesi(scena), [scena])
  const strisce = useMemo(() => accesi.volte.map(creaCielo), [accesi])
  const stelle = useMemo(() => creaStelle(quale === 'casa' ? VOLTA_DI_CASA : VOLTA), [quale])
  useEffect(() => () => strisce.forEach((striscia) => striscia.dispose()), [strisce])
  useEffect(() => () => stelle.dispose(), [stelle])

  function mostra(luce: Luce) {
    sfondo.current!.copy(luce.volta[0])
    daSopra.current!.color.copy(luce.cielo)
    daSopra.current!.groundColor.copy(luce.terra)
    daSopra.current!.intensity = luce.forzaCielo
    daDavanti.current!.color.copy(luce.sole)
    daDavanti.current!.intensity = luce.forzaSole
    luciDelleStelle.current!.opacity = MathUtils.smoothstep(luce.lampade, 0.5, 1)
    lampade.current = luce.lampade
    accendi(accesi, luce.lampade)
    for (const striscia of strisce) {
      dipingiCielo(striscia, luce.volta)
    }
  }

  // prima ancora del primo fotogramma, e di nuovo se cambia il luogo
  useLayoutEffect(() => {
    montaCielo(accesi.volte, strisce)
    daDavanti.current!.target.position.copy(centro)
    daDavanti.current!.target.updateMatrixWorld()
    mostrata.current = cheOra()
    mostra(luceDelle(mostrata.current, giornata, tappe))
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [scena, giornata, strisce])

  useFrame((stato) => {
    orologio.value = fermo ? 0 : stato.clock.elapsedTime
    const ora = cheOra()
    if (Math.abs(ora - mostrata.current) >= UN_PASSO) {
      mostrata.current = ora
      mostra(luceDelle(ora, giornata, tappe))
    }
  })

  return (
    <>
      <color ref={sfondo} attach="background" args={[giornata.giorno.volta[0]]} />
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
      <Nuvole quale={quale} />
      <Animali quale={quale} lampade={lampade} />
      <Piccioni quale={quale} />
    </>
  )
}

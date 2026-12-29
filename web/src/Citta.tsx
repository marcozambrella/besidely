// La città attorno al palazzo della home: la luce dell'ora vera, i passanti, le papere, la mongolfiera, le finestre.
// Il modello è palazzo.glb (modelli3d/crea_palazzo.py e crea_citta.py). Palazzo3D.tsx la mostra con una riga.
import { Suspense, useEffect, useMemo, useRef } from 'react'
import { useFrame, useThree } from '@react-three/fiber'
import { MathUtils, MeshStandardMaterial } from 'three'
import type { Group, Mesh, MeshBasicMaterial, Object3D } from 'three'
import type { Amico } from './api.ts'
import { Ambiente } from './Ambiente.tsx'
import { AmiciAllaFinestra } from './AmiciAllaFinestra.tsx'
import { useExtra } from './fatica.ts'
import { Folla } from './Folla.tsx'
import { lampadeAdesso, oraDiCasa, TAPPE_DI_CASA } from './ore.ts'

const OGNI_TANTO = 5000 // millisecondi: nelle altre pagine si ridisegna solo per far passare l'ora
const FILE = 3
const COLONNE = 6

// ---------- Le finestre del palazzo ----------

/** Sparse, ma sempre le stesse: chi torna ritrova il suo palazzo. */
function siAccende(fila: number, colonna: number): boolean {
  return (fila * 5 + colonna * 3) % 7 < 4
}

function useFinestre(scena: Object3D) {
  const [spento, acceso] = useMemo(() => {
    const vetro = { name: 'vetro', color: '#4A5A7E', transparent: true, opacity: 0.72, roughness: 0.3 }
    return [
      new MeshStandardMaterial(vetro),
      new MeshStandardMaterial({ ...vetro, emissive: '#FFC061', emissiveIntensity: 0 }),
    ]
  }, [])

  useEffect(() => {
    for (let fila = 0; fila < FILE; fila++) {
      for (let colonna = 0; colonna < COLONNE; colonna++) {
        scena.getObjectByName(`vetro_${fila}_${colonna}`)!.traverse((nodo) => {
          const maglia = nodo as Mesh
          // nel nodo ci sono anche i legni della finestra, che restano come sono
          if (maglia.isMesh && (maglia.material as MeshStandardMaterial).name === 'vetro') {
            maglia.material = siAccende(fila, colonna) ? acceso : spento
          }
        })
      }
    }
    return () => {
      spento.dispose()
      acceso.dispose()
    }
  }, [scena, spento, acceso])

  useFrame(() => {
    acceso.emissiveIntensity = MathUtils.smoothstep(lampadeAdesso(), 0.2, 0.7)
  })
}

// ---------- Quello che si muove ----------

const PAPERE = [
  { x: 18.4, z: 0.6, largo: 1.9, giro: 0 },
  { x: 18.9, z: 0.9, largo: 1.6, giro: 0.5 },
]

/** Le papere girano piano nel laghetto: la prima è quella del file, l'altra è la sua copia più piccola. */
function Papere({ scena }: { scena: Object3D }) {
  const tutte = useMemo(() => {
    const prima = scena.getObjectByName('papera')!
    prima.visible = false
    const copie = []
    for (let numero = 0; numero < PAPERE.length; numero++) {
      const copia = prima.clone()
      copia.visible = true
      copia.scale.multiplyScalar(numero === 0 ? 1 : 0.75)
      copie.push(copia)
    }
    return copie
  }, [scena])

  useFrame((stato) => {
    for (let numero = 0; numero < tutte.length; numero++) {
      const { x, z, largo, giro } = PAPERE[numero]
      const angolo = stato.clock.elapsedTime * 0.12 - giro
      const papera = tutte[numero]
      papera.position.x = x + largo * Math.cos(angolo)
      papera.position.z = z + 0.8 * largo * Math.sin(angolo)
      papera.position.y = 0.1 + 0.015 * Math.sin(stato.clock.elapsedTime * 1.7 + numero)
      // il becco è verso +x: si gira nella direzione in cui va
      papera.rotation.y = Math.atan2(-0.8 * Math.cos(angolo), -Math.sin(angolo))
    }
  })
  return tutte.map((papera) => <primitive object={papera} key={papera.uuid} />)
}

/** La luna sale la sera e scende prima dell'alba, da sinistra a destra. */
function Luna() {
  const luna = useRef<Group>(null)
  const chiarore = useRef<MeshBasicMaterial>(null)
  useFrame(() => {
    const quota = ((oraDiCasa() * 24 + 24 - 18) % 24) / 12 // 0 alle sei di sera, 1 alle sei di mattina
    luna.current!.position.x = 30 - 40 * Math.abs(quota - 0.35)
    luna.current!.position.y = 38 - 14 * Math.abs(quota - 0.35)
    chiarore.current!.opacity = MathUtils.smoothstep(lampadeAdesso(), 0.55, 0.95)
    luna.current!.visible = chiarore.current!.opacity > 0
  })
  return (
    <group ref={luna} position-z={-57}>
      <mesh>
        <circleGeometry args={[2.5, 40]} />
        <meshBasicMaterial ref={chiarore} color="#FFF0CF" transparent toneMapped={false} />
      </mesh>
    </group>
  )
}

function Mongolfiera({ scena }: { scena: Object3D }) {
  useFrame((stato) => {
    const tempo = stato.clock.elapsedTime
    const pallone = scena.getObjectByName('mongolfiera')!
    pallone.position.x = -24 + 5 * Math.sin(tempo * 0.02)
    pallone.position.y = 33 + 0.8 * Math.sin(tempo * 0.18)
    pallone.rotation.y = tempo * 0.03
  })
  return null
}

const STRADA = 62 // metri dal centro a dove l'automobile sparisce
const OGNI_QUANTO = 26 // secondi da un passaggio all'altro
const TRAVERSATA = 13 // secondi da un capo all'altro della strada

/** Un'automobile passa davanti al palazzo, da sinistra a destra. Negli altri posti no: lì passa la telecamera. */
function Automobile({ scena, passa }: { scena: Object3D; passa: boolean }) {
  useFrame((stato) => {
    const automobile = scena.getObjectByName('automobile')!
    const quota = (stato.clock.elapsedTime % OGNI_QUANTO) / TRAVERSATA
    automobile.visible = passa && quota < 1
    automobile.position.x = -STRADA + 2 * STRADA * quota
  })
  return null
}

const SPALANCATA = 1.75 // radianti, verso l'interno

/** Si apre a chi va in Friends, perché la telecamera entra di lì, e si richiude quando esce. */
function Portone({ scena, aperto }: { scena: Object3D; aperto: boolean }) {
  const arrivo = aperto ? SPALANCATA : 0
  useFrame((stato, passati) => {
    const portone = scena.getObjectByName('porta_ingresso')!
    const secondi = Math.min(passati, 0.1)
    portone.rotation.y = MathUtils.damp(portone.rotation.y, arrivo, 5, secondi)
    if (Math.abs(portone.rotation.y - arrivo) > 0.001) {
      stato.invalidate() // si disegna solo quando serve: finché gira, serve
    }
  })
  return null
}

// ---------- Tutto insieme ----------

interface ProprietaCitta {
  scena: Object3D
  vista: string
  amici: Amico[]
}

/** Sta dentro il Canvas di Palazzo3D, al posto delle luci. Il palazzo si vede solo senza "Less motion". */
export function Citta({ scena, vista, amici }: ProprietaCitta) {
  const invalida = useThree((stato) => stato.invalidate)
  const inCasa = vista === 'home'
  const extra = useExtra()
  const sole = scena.getObjectByName('sole')!
  const centro = scena.getObjectByName('centro')!
  useFinestre(scena)

  useFrame(() => {
    if (inCasa) {
      invalida() // la strada vive: subito un altro fotogramma
    }
  })
  useEffect(() => {
    const giro = setInterval(() => invalida(), OGNI_TANTO)
    return () => clearInterval(giro)
  }, [invalida])

  return (
    <>
      <Ambiente
        scena={scena}
        cheOra={oraDiCasa}
        tappe={TAPPE_DI_CASA}
        sole={sole.position}
        centro={centro.position}
        quale="casa"
      />
      {/* andando in un altro posto la telecamera passa sul marciapiede: i passanti le lasciano la strada */}
      <Folla quale="casa" via={!inCasa} />
      {/* in Study Rooms le finestre spariscono, e con loro chi è affacciato */}
      <group visible={vista !== 'rooms'}>
        <Suspense fallback={null}>
          <AmiciAllaFinestra scena={scena} amici={amici} />
        </Suspense>
      </group>
      <Papere scena={scena} />
      <Mongolfiera scena={scena} />
      <Portone scena={scena} aperto={vista === 'friends'} />
      <Automobile scena={scena} passa={inCasa && extra} />
      <Luna />
    </>
  )
}

// Il palazzo in 3D e la telecamera che ci gira intorno. Si disegna solo mentre si muove qualcosa.
//
// Il file è palazzo.glb. Il sito cerca questi nodi per nome:
//   vista_<nome>, guarda_<nome>   da dove si guarda in quella pagina, e verso dove
//   etichetta_<nome>              dove sta il cartello di quel posto nella home
//   finestre                      le finestre della facciata: in Study Rooms spariscono e ci sono quelle vere
//   sole                          da dove viene la luce. Sul nodo i colori: cielo, terra, forza_cielo, colore, forza.
//                                 Le ombre sono dipinte nel modello per questa luce: cambiarla qui le farebbe sbagliare
// Su vista_<nome>: `larga`, i metri che si devono vedere anche sul telefono; `scende`, di quanti metri la telecamera
// può scendere scorrendo la pagina.
import { Suspense, useEffect, useMemo, useRef, useState } from 'react'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { useGLTF } from '@react-three/drei'
import { MathUtils, Vector3 } from 'three'
import type { Object3D, PerspectiveCamera } from 'three'
import { TONO_VIVIDO } from './colore.ts'
import { indirizzoModello } from './modelli.ts'

const APERTURA = Math.tan(MathUtils.degToRad(18)) // la tangente di mezza altezza, sugli schermi larghi
const PRONTEZZA = 7 // più è alto, prima arriva: così il viaggio dura circa un secondo
const TROPPO_LENTO = 0.07 // secondi tra un fotogramma e l'altro: sotto i 15 al secondo il viaggio dà fastidio
const POCHI = 8 // fotogrammi: con meno non si può dire niente

interface Punto {
  dove: Vector3
  verso: Vector3
  apertura: number
}

export default function Palazzo3D({ vista, suLento }: { vista: string; suLento: () => void }) {
  const [pronto, setPronto] = useState(false)
  return (
    <div className={pronto ? 'vivo pronto' : 'vivo'}>
      <Canvas frameloop="demand" dpr={[1, 1.5]} gl={{ toneMapping: TONO_VIVIDO }}>
        <Suspense fallback={null}>
          <Edificio vista={vista} suPronto={() => setPronto(true)} suLento={suLento} />
        </Suspense>
      </Canvas>
    </div>
  )
}

function Edificio(props: { vista: string; suPronto: () => void; suLento: () => void }) {
  const { scene } = useGLTF(indirizzoModello('palazzo'))
  const { vista, suPronto } = props
  const invalida = useThree((stato) => stato.invalidate)

  useEffect(() => {
    suPronto()
    document.documentElement.dataset.palazzo = 'vivo' // lo aspettano le prove
    return () => {
      delete document.documentElement.dataset.palazzo
      staccaCartelli(scene)
    }
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    scene.getObjectByName('finestre')!.visible = vista !== 'rooms'
    invalida()
  }, [scene, vista, invalida])

  const sole = scene.getObjectByName('sole')!
  const { cielo, terra, forza_cielo, colore, forza } = sole.userData
  return (
    <>
      <hemisphereLight args={[cielo, terra, forza_cielo]} />
      <directionalLight position={sole.position} color={colore} intensity={forza} />
      <primitive object={scene} />
      <Telecamera scena={scene} vista={vista} suLento={props.suLento} />
    </>
  )
}

function posizione(scena: Object3D, nome: string): Vector3 {
  return scena.getObjectByName(nome)!.getWorldPosition(new Vector3())
}

function Telecamera({ scena, vista, suLento }: { scena: Object3D; vista: string; suLento: () => void }) {
  const misure = useThree((stato) => stato.size)
  const invalida = useThree((stato) => stato.invalidate)
  const adesso = useRef<Punto | null>(null)
  const guida = useRef<Punto | null>(null)
  const viaggio = useRef({ secondi: 0, fotogrammi: 0 })

  const meta = useMemo(() => {
    const nodo = scena.getObjectByName('vista_' + vista)!
    const dove = posizione(scena, 'vista_' + vista)
    const verso = posizione(scena, 'guarda_' + vista)
    // sugli schermi stretti ci si apre quanto basta per la larghezza chiesta
    const serve = nodo.userData.larga / 2 / dove.distanceTo(verso) / (misure.width / misure.height)
    const apertura = Math.max(APERTURA, serve)
    return { dove, verso, apertura, scende: nodo.userData.scende ?? 0 }
  }, [scena, vista, misure])

  useEffect(() => {
    invalida()
    window.addEventListener('scroll', invalida as () => void)
    return () => window.removeEventListener('scroll', invalida as () => void)
  }, [meta, invalida])

  useFrame((stato, passato) => {
    const camera = stato.camera as PerspectiveCamera
    if (adesso.current === null || guida.current === null) {
      // la prima volta si è già arrivati: dietro c'è l'immagine ferma della stessa vista
      adesso.current = { dove: meta.dove.clone(), verso: meta.verso.clone(), apertura: meta.apertura }
      guida.current = { dove: meta.dove.clone(), verso: meta.verso.clone(), apertura: meta.apertura }
    }
    // la guida va verso la meta e la telecamera insegue la guida: parte piano, arriva piano, e può cambiare strada
    const quota = 1 - Math.exp(-Math.min(passato, 0.05) * PRONTEZZA)
    insegui(guida.current, meta, quota)
    insegui(adesso.current, guida.current, quota)
    const { dove, verso, apertura } = adesso.current
    const manca = dove.distanceTo(meta.dove) + verso.distanceTo(meta.verso)

    // scorrendo la pagina il muro si muove insieme alle finestre che ci stanno sopra
    const metriPerPixel = (2 * apertura * dove.distanceTo(verso)) / misure.height
    const sceso = Math.min(window.scrollY * metriPerPixel, meta.scende)
    camera.position.set(dove.x, dove.y - sceso, dove.z)
    camera.lookAt(verso.x, verso.y - sceso, verso.z)
    camera.fov = MathUtils.radToDeg(Math.atan(apertura)) * 2
    camera.updateProjectionMatrix()
    camera.updateMatrixWorld()
    if (vista === 'home' && manca > 0.01) {
      appendiCartelli(scena, camera)
    } else {
      staccaCartelli(scena)
    }

    if (manca > 0.01) {
      // il primo non si conta: porta con sé tutto il tempo in cui la telecamera era ferma
      if (viaggio.current.fotogrammi > 0) {
        viaggio.current.secondi += passato
      }
      viaggio.current.fotogrammi += 1
      invalida()
      return
    }
    const { secondi, fotogrammi } = viaggio.current
    viaggio.current = { secondi: 0, fotogrammi: 0 }
    if (fotogrammi > POCHI && secondi / fotogrammi > TROPPO_LENTO) {
      suLento()
    }
  })
  return null
}

function insegui(chi: Punto, cosa: Punto, quota: number) {
  chi.dove.lerp(cosa.dove, quota)
  chi.verso.lerp(cosa.verso, quota)
  chi.apertura += (cosa.apertura - chi.apertura) * quota
}

/** Mentre la telecamera viaggia i cartelli della home la seguono: in Casa.tsx leggono --x-shop e --y-shop. */
function appendiCartelli(scena: Object3D, camera: PerspectiveCamera) {
  const stile = document.documentElement.style
  scena.traverse((nodo) => {
    if (nodo.name.startsWith('etichetta_')) {
      const punto = nodo.getWorldPosition(new Vector3()).project(camera)
      const nome = nodo.name.slice('etichetta_'.length)
      stile.setProperty('--x-' + nome, (punto.x + 1) * 50 + 'vw')
      stile.setProperty('--y-' + nome, (1 - punto.y) * 50 + 'dvh')
    }
  })
}

/** Arrivati, ogni cartello torna al posto scritto in Casa.tsx: è lo stesso. */
function staccaCartelli(scena: Object3D) {
  const stile = document.documentElement.style
  scena.traverse((nodo) => {
    if (nodo.name.startsWith('etichetta_')) {
      const nome = nodo.name.slice('etichetta_'.length)
      stile.removeProperty('--x-' + nome)
      stile.removeProperty('--y-' + nome)
    }
  })
}

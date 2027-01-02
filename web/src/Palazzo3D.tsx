// Il palazzo in 3D e la telecamera che ci gira intorno. Nella home si disegna sempre, perché la strada vive; nelle altre
// pagine solo mentre si muove qualcosa.
//
// Il file è palazzo.glb. Il sito cerca questi nodi per nome:
//   vista_<nome>, guarda_<nome>   da dove si guarda in quella pagina, e verso dove
//   etichetta_<nome>              dove sta il cartello di quel posto nella home
//   finestre                      le finestre della facciata: in Study Rooms spariscono e ci sono quelle vere
//   sole                          da dove viene la luce. I colori, l'ora e tutto quello che si muove stanno in Citta.tsx
// Su vista_<nome>: `larga`, i metri che si devono vedere anche sul telefono; `scende`, di quanti metri la telecamera
// può scendere scorrendo la pagina.
import { Suspense, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { useGLTF } from '@react-three/drei'
import { CubicBezierCurve3, MathUtils, Vector3 } from 'three'
import type { Object3D, PerspectiveCamera } from 'three'
import { Citta } from './Citta.tsx'
import { TONO_VIVIDO } from './colore.ts'
import { finezza, SENZA_EXTRA, useGradino } from './fatica.ts'
import { indirizzoModello } from './modelli.ts'
import { Respiro } from './Respiro.tsx'
import { useScenario, VIAGGIO } from './viaggio.ts'

const APERTURA = Math.tan(MathUtils.degToRad(18)) // la tangente di mezza altezza, sugli schermi larghi
const DURATA = VIAGGIO / 1000 // secondi
const PASSO_INDIETRO = 7 // metri
const TROPPO_LENTO = 0.07 // secondi tra un fotogramma e l'altro: sotto i 15 al secondo il viaggio dà fastidio
const LUNGHISSIMO = 1 // secondi: un fotogramma così è un computer sospeso o la scheda del browser cambiata
const ULTIMA_PROVA = 2 // viaggi lenti di fila, quando non c'è più niente da togliere, e resta l'immagine ferma
const COL_DITO = window.matchMedia('(pointer: coarse)').matches // telefoni e tablet

interface Punto {
  vista: string
  dove: Vector3
  verso: Vector3
  apertura: number
}

interface Viaggio {
  partenza: Punto
  strada: CubicBezierCurve3
  secondi: number
  fotogrammi: number
  interruzioni: number // i fotogrammi lunghissimi
}

interface ProprietaPalazzo {
  vista: string
  suLento: () => void
}

interface ProprietaEdificio extends Omit<ProprietaPalazzo, 'suLento'> {
  suPronto: () => void
  suViaggio: (lento: boolean) => void
}

export default function Palazzo3D(props: ProprietaPalazzo) {
  const [pronto, setPronto] = useState(false)
  const [sceso, setGradino] = useState(0)
  const gradino = useGradino(sceso)
  const lenti = useRef(0)

  /** Un viaggio lento può essere un caso: fa scendere di un gradino, e solo in fondo alla scala si spegne il 3D. */
  function giudicaViaggio(lento: boolean) {
    if (!lento) {
      lenti.current = 0
    } else if (gradino < SENZA_EXTRA) {
      setGradino(gradino + 1)
    } else {
      lenti.current += 1
      if (lenti.current === ULTIMA_PROVA) {
        props.suLento()
      }
    }
  }

  return (
    <div className={pronto ? 'vivo pronto' : 'vivo'}>
      {/* offsetSize: nel profilo Palazzo.css ingrandisce il palazzo. Chi apre il sito da lì avrebbe poi una home più larga */}
      <Canvas
        frameloop="demand"
        dpr={finezza(gradino)}
        resize={{ offsetSize: true }}
        gl={{ toneMapping: TONO_VIVIDO }}
      >
        <Suspense fallback={null}>
          <Respiro
            gradino={gradino}
            suGradino={setGradino}
            conta={props.vista === 'home' && gradino < SENZA_EXTRA}
          >
            <Edificio {...props} suPronto={() => setPronto(true)} suViaggio={giudicaViaggio} />
          </Respiro>
        </Suspense>
      </Canvas>
    </div>
  )
}

function Edificio(props: ProprietaEdificio) {
  const { scene } = useGLTF(indirizzoModello('palazzo'))
  const { vista, suPronto } = props
  const scenario = useScenario(vista)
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

  // prima di disegnare: gli scorci in Citta.tsx spariscono nello stesso fotogramma
  useLayoutEffect(() => {
    scene.getObjectByName('finestre')!.visible = scenario !== 'rooms'
    // dietro alle finestre ci sono i vani: qui li copre un muro pieno, che nel file sta più avanti di un metro
    const muroPieno = scene.getObjectByName('muro_pieno')!
    muroPieno.visible = scenario === 'rooms'
    muroPieno.position.z = -1.05
    invalida()
  }, [scene, scenario, invalida])

  return (
    <>
      <Citta scena={scene} vista={vista} scenario={scenario} />
      <primitive object={scene} />
      <Telecamera scena={scene} vista={vista} suViaggio={props.suViaggio} />
    </>
  )
}

function posizione(scena: Object3D, nome: string): Vector3 {
  return scena.getObjectByName(nome)!.getWorldPosition(new Vector3())
}

/**
 * Il viaggio da un posto all'altro. La strada è una curva: si esce dal posto di prima camminando all'indietro e si entra
 * in quello nuovo andando dritti, come da una porta. Il tempo è fisso, così Palazzo.tsx sa quando far comparire la pagina.
 */
function Telecamera(props: Omit<ProprietaEdificio, 'suPronto'> & { scena: Object3D }) {
  const { scena, vista, suViaggio } = props
  const misure = useThree((stato) => stato.size)
  const invalida = useThree((stato) => stato.invalidate)
  const adesso = useRef<Punto | null>(null)
  const viaggio = useRef<Viaggio | null>(null)
  const eraInterrotto = useRef(false) // il viaggio di prima

  const meta = useMemo(() => {
    const nodo = scena.getObjectByName('vista_' + vista)!
    const dove = posizione(scena, 'vista_' + vista)
    const verso = posizione(scena, 'guarda_' + vista)
    // sugli schermi stretti ci si apre quanto basta per la larghezza chiesta
    const serve = nodo.userData.larga / 2 / dove.distanceTo(verso) / (misure.width / misure.height)
    const apertura = Math.max(APERTURA, serve)
    return { vista, dove, verso, apertura, scende: nodo.userData.scende ?? 0 }
  }, [scena, vista, misure])

  useEffect(() => {
    invalida()
    if (COL_DITO) {
      return // il muro sta fermo: ridisegnarlo a ogni passo faceva andare a scatti lo scorrimento
    }
    window.addEventListener('scroll', invalida as () => void)
    return () => window.removeEventListener('scroll', invalida as () => void)
  }, [meta, invalida])

  useFrame((stato, passato) => {
    const camera = stato.camera as PerspectiveCamera
    if (adesso.current === null) {
      // la prima volta si è già arrivati: dietro c'è l'immagine ferma della stessa vista
      adesso.current = { vista, dove: meta.dove.clone(), verso: meta.verso.clone(), apertura: meta.apertura }
    }
    if (adesso.current.vista !== vista) {
      viaggio.current = parti(adesso.current, meta, viaggio.current !== null)
      adesso.current.vista = vista
    }
    if (viaggio.current === null) {
      copiaPunto(adesso.current, meta) // lo schermo può aver cambiato misura
    } else {
      // il primo fotogramma porta con sé tutto il tempo in cui la telecamera era ferma
      if (viaggio.current.fotogrammi > 0) {
        viaggio.current.secondi += passato
        if (passato > LUNGHISSIMO) {
          viaggio.current.interruzioni += 1
        }
      }
      viaggio.current.fotogrammi += 1
      avanza(adesso.current, viaggio.current, meta)
      const { secondi, fotogrammi, interruzioni } = viaggio.current
      if (secondi >= DURATA) {
        viaggio.current = null
        copiaPunto(adesso.current, meta)
        // interrotto una volta è un caso e non si giudica; due viaggi di fila, è il computer che va così
        const interrotto = interruzioni === 1
        if (!interrotto || eraInterrotto.current) {
          suViaggio(secondi / fotogrammi > TROPPO_LENTO)
        }
        eraInterrotto.current = interrotto
      }
      invalida()
    }
    const { dove, verso, apertura } = adesso.current

    // scorrendo la pagina il muro si muove insieme alle finestre che ci stanno sopra
    const metriPerPixel = (2 * apertura * dove.distanceTo(verso)) / misure.height
    let sceso = 0
    if (!COL_DITO) {
      sceso = Math.min(window.scrollY * metriPerPixel, meta.scende)
    }
    camera.position.set(dove.x, dove.y - sceso, dove.z)
    camera.lookAt(verso.x, verso.y - sceso, verso.z)
    camera.fov = MathUtils.radToDeg(Math.atan(apertura)) * 2
    camera.updateProjectionMatrix()
    camera.updateMatrixWorld()
    if (vista === 'home' && viaggio.current !== null) {
      appendiCartelli(scena, camera)
    } else {
      staccaCartelli(scena)
    }
  })
  return null
}

function copiaPunto(chi: Punto, cosa: Punto) {
  chi.dove.copy(cosa.dove)
  chi.verso.copy(cosa.verso)
  chi.apertura = cosa.apertura
}

/** Un passo indietro rispetto a dove si guarda: è da lì che si entra e si esce. Dalla home si parte e si arriva. */
function soglia(punto: Punto): Vector3 {
  const fuori = punto.dove.clone()
  if (punto.vista !== 'home') {
    fuori.addScaledVector(punto.dove.clone().sub(punto.verso).normalize(), PASSO_INDIETRO)
  }
  return fuori
}

function parti(da: Punto, a: Punto, aMeta: boolean): Viaggio {
  const partenza = { ...da, dove: da.dove.clone(), verso: da.verso.clone() }
  // chi cambia idea a metà strada è già fuori: va dritto verso il posto nuovo
  const esce = aMeta ? da.dove.clone() : soglia(da)
  return {
    partenza,
    strada: new CubicBezierCurve3(partenza.dove, esce, soglia(a), a.dove),
    secondi: 0,
    fotogrammi: 0,
    interruzioni: 0,
  }
}

function avanza(chi: Punto, viaggio: Viaggio, meta: Punto) {
  const quota = MathUtils.smoothstep(viaggio.secondi, 0, DURATA)
  viaggio.strada.getPoint(quota, chi.dove)
  chi.verso.lerpVectors(viaggio.partenza.verso, meta.verso, quota)
  chi.apertura = MathUtils.lerp(viaggio.partenza.apertura, meta.apertura, quota)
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

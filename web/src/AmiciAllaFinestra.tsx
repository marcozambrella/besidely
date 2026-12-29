// Gli amici di chi guarda, affacciati alle finestre del palazzo: chi studia scrive, chi è collegato si guarda intorno, gli
// altri dormono. Senza amici non c'è niente, e le finestre sono quelle di sempre.
// Chi ha scelto di nascondersi arriva dal server come non collegato: qui dorme, come tutti quelli che non ci sono.
import { useEffect, useMemo, useRef } from 'react'
import { useFrame, useThree } from '@react-three/fiber'
import { CustomBlending, DstColorFactor, OneFactor } from 'three'
import type { MeshBasicMaterial, Object3D } from 'three'
import type { Amico, Presenza } from './api.ts'
import { Avatar3D } from './Avatar3D.tsx'
import { lampadeAdesso } from './ore.ts'

// I vetri dove stanno, uno per amico: lontano dalla scala antincendio, e mai sotto le insegne della home, a nessuna misura
// dello schermo. Sul telefono le insegne coprono di più, e sei persone sono troppe
const FINESTRE = ['vetro_1_2', 'vetro_1_4', 'vetro_0_1', 'vetro_2_5', 'vetro_0_2', 'vetro_1_5']
const SUL_TELEFONO = ['vetro_1_4', 'vetro_0_3', 'vetro_2_5']
const STRETTO = 700 // pixel

const PRIMA: Presenza['stato'][] = ['studying', 'online', 'offline']
const MEZZO_VETRO = 1 // metri dal centro del vetro al davanzale
const DIETRO = 0.5 // quanto stanno dietro al vetro: il vano è profondo 0,9
const SEDUTA = 0.42
const GRANDE = 1.15 // un po' più grandi del vero, per riconoscerli dalla strada
const LAMPADA = '#FFC987'

/** I primi da mostrare: prima chi studia, poi chi è collegato, poi gli altri. */
function scegli(amici: Amico[], quanti: number): Amico[] {
  const scelti: Amico[] = []
  for (const stato of PRIMA) {
    for (const amico of amici) {
      if (amico.presenza.stato === stato && scelti.length < quanti) {
        scelti.push(amico)
      }
    }
  }
  return scelti
}

function Affacciato({ amico, vetro }: { amico: Amico; vetro: Object3D }) {
  const { stato } = amico.presenza
  // la finestra è aperta: con il vetro davanti la faccia si vedrebbe male
  useEffect(() => {
    vetro.visible = false
    return () => {
      vetro.visible = true
    }
  }, [vetro])

  // Di sera hanno la luce accesa. Sei lampade vere dimezzano i fotogrammi, perché pesano su tutta la città: al posto del
  // vetro c'è un velo che moltiplica quello che ha dietro, fino a quasi il doppio
  const velo = useRef<MeshBasicMaterial>(null)
  useFrame(() => {
    velo.current!.color.set(LAMPADA).multiplyScalar(lampadeAdesso())
  })

  const { x, y, z } = vetro.position
  const seduto = stato !== 'online'
  return (
    <>
      <mesh position={[x, y, z]}>
        <planeGeometry args={[1.24, 2 * MEZZO_VETRO]} />
        <meshBasicMaterial
          ref={velo}
          transparent
          depthWrite={false}
          toneMapped={false}
          blending={CustomBlending}
          blendSrc={DstColorFactor}
          blendDst={OneFactor}
        />
      </mesh>
      <group position={[x, y - MEZZO_VETRO, z - DIETRO]} scale={GRANDE}>
        {seduto && (
          <mesh position={[0, SEDUTA / 2, -0.12]}>
            <boxGeometry args={[0.6, SEDUTA, 0.4]} />
            <meshStandardMaterial color="#8E5A34" />
          </mesh>
        )}
        <Avatar3D
          avatar={amico.avatar}
          seduto={seduto}
          seduta={SEDUTA}
          dorme={stato === 'offline'}
          attesa={stato === 'studying' ? 'scrivere' : undefined}
        />
      </group>
    </>
  )
}

/** Sta accanto al palazzo: `scena` è il modello, con i vetri da aprire. */
export function AmiciAllaFinestra({ scena, amici }: { scena: Object3D; amici: Amico[] }) {
  const finestre = useThree((stato) => (stato.size.width < STRETTO ? SUL_TELEFONO : FINESTRE))
  const scelti = useMemo(() => scegli(amici, finestre.length), [amici, finestre])
  const affacciati = []
  for (let numero = 0; numero < scelti.length; numero++) {
    const vetro = scena.getObjectByName(finestre[numero])!
    affacciati.push(<Affacciato key={scelti[numero].id} amico={scelti[numero]} vetro={vetro} />)
  }
  return affacciati
}

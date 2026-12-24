// Un luogo in piccolo nella pagina dell'aula: è la stessa stanza 3D dove si entra, con chi c'è e i suoi oggetti.
import { Suspense, useEffect, useRef } from 'react'
import { Canvas, useThree } from '@react-three/fiber'
import { NeutralToneMapping } from 'three'
import { Luogo3D } from './Luogo3D.tsx'
import type { InScena } from './Luogo3D.tsx'

const PROPORZIONI = 1.6 // larghezza diviso altezza: per queste sono composti i luoghi
const PIU_IN_BASSO = 0.62 // di quello che avanza in altezza, quanto si taglia sopra: le persone stanno in basso

interface Proprieta {
  luogo: string
  persone: (InScena | null)[] // null = un posto vuoto
  oggetti: string[]
  suPronta: () => void
}

export default function Anteprima3D(props: Proprieta) {
  return (
    <Canvas shadows="percentage" dpr={[1, 1.5]} gl={{ toneMapping: NeutralToneMapping }}>
      <Suspense fallback={null}>
        <Dentro {...props} />
      </Suspense>
    </Canvas>
  )
}

function Dentro({ luogo, persone, oggetti, suPronta }: Proprieta) {
  const { width, height } = useThree((stato) => stato.size)
  const scritte = useRef(null) // i nomi stanno nella pagina, non sopra le teste

  useEffect(() => {
    suPronta()
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // la striscia è più larga del luogo: si riempie in larghezza e si taglia un po' sopra e un po' sotto
  const alto = Math.max(height, width / PROPORZIONI)
  const libero = { x: 0, y: (height - alto) * PIU_IN_BASSO, largo: width, alto }
  return (
    <Luogo3D
      quale={luogo}
      stanza="anteprima"
      io=""
      scarto={0}
      persone={persone}
      segnati={[]}
      scritte={scritte}
      libero={libero}
      spiega={null}
      lavagna={null}
      schermo={null}
      oggetti={oggetti}
    />
  )
}

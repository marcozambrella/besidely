// Dentro un Canvas, attorno alla scena: conta i fotogrammi per cinque volte mezzo secondo e, se sono pochi in almeno
// quattro, scende di un gradino.
import type { ReactNode } from 'react'
import { PerformanceMonitor } from '@react-three/drei'
import { Extra, SENZA_EXTRA } from './fatica.ts'

// fotogrammi al secondo: sotto, da ogni gradino si scende al prossimo. Meno di 30, che è il normale di un telefono in
// risparmio energetico e di certi schermi
const POCHI = [24, 24, 15]

interface ProprietaRespiro {
  gradino: number
  suGradino: (gradino: number) => void
  conta: boolean // solo dove la scena si ridisegna di continuo: altrove i fotogrammi sono pochi apposta
  children: ReactNode
}

export function Respiro({ gradino, suGradino, conta, children }: ProprietaRespiro) {
  return (
    <Extra value={gradino < SENZA_EXTRA}>
      {conta && (
        <PerformanceMonitor
          ms={500}
          iterations={5}
          bounds={() => [POCHI[gradino], Infinity]}
          onDecline={() => suGradino(gradino + 1)}
        />
      )}
      {children}
    </Extra>
  )
}

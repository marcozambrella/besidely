// Sid sulle strisce davanti al palazzo: saluta chi apre il sito e chi lo tocca, e il giorno del compleanno fa festa.
import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import type { Gesto } from './animazioni.ts'
import type { Progressi } from './api.ts'
import { SidVivo } from './RitrattoVivo.tsx'

// millisecondi
const SALUTO = 2600
const FESTA = 4000

let salutato = false // una volta sola per ogni apertura del sito: tornando alla home Sid fa le sue cose

export function SidDiCasa({ progressi }: { progressi: Progressi }) {
  const compleanno = progressi.regalo_compleanno
  const [gesto, setGesto] = useState<Gesto | null>(null)

  useEffect(() => {
    if (gesto === null) {
      return
    }
    const fine = setTimeout(() => setGesto(null), gesto === 'festeggia' ? FESTA : SALUTO)
    return () => clearTimeout(fine)
  }, [gesto])

  function arriva() {
    if (compleanno) {
      setGesto('festeggia')
    } else if (!salutato) {
      setGesto('saluta')
    }
    salutato = true
  }

  const { livello, spenta } = progressi.mascotte
  return (
    <div className="sid-di-casa">
      {compleanno && (
        <p className="fumetto">
          Happy birthday! <Link to="/shop">Your gift is in the shop</Link>
        </p>
      )}
      <button aria-label="Say hi to Sid" onClick={() => setGesto('saluta')}>
        <SidVivo sid={{ sid: livello, spento: spenta }} gesto={gesto} suVivo={arriva} />
      </button>
    </div>
  )
}

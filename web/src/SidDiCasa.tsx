// Sid sulle strisce davanti al palazzo: saluta chi apre il sito e chi lo tocca, e fa festa per un premio della streak o
// per il compleanno.
import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import type { Gesto } from './animazioni.ts'
import type { Progressi } from './api.ts'
import { useUtente } from './contesto.ts'
import { PremioNuovo } from './PremioNuovo.tsx'
import { SidVivo } from './RitrattoVivo.tsx'
import { premiNuovi, sidDi } from './sid.ts'

// millisecondi
const SALUTO = 2600
const FESTA = 4000

let salutato = false // una volta sola per ogni apertura del sito: tornando alla home Sid fa le sue cose

export function SidDiCasa({ progressi }: { progressi: Progressi }) {
  const { utente } = useUtente()
  const compleanno = progressi.regalo_compleanno
  const [premi, setPremi] = useState(() => premiNuovi(progressi.premi_nuovi))
  const [toccato, setToccato] = useState(false)
  const [gesto, setGesto] = useState<Gesto | null>(null)

  useEffect(() => {
    if (gesto === null) {
      return
    }
    const fine = setTimeout(() => setGesto(null), gesto === 'festeggia' ? FESTA : SALUTO)
    return () => clearTimeout(fine)
  }, [gesto])

  function arriva() {
    if (premi.length > 0 || compleanno) {
      setGesto('festeggia')
    } else if (!salutato) {
      setGesto('saluta')
    }
    salutato = true
  }

  function messo() {
    setPremi([])
    setGesto('festeggia')
  }

  function tocca() {
    setToccato(true)
    setGesto('saluta')
  }

  return (
    <div className="sid-di-casa">
      <div className="fumetto" role="status">
        {premi.length > 0 && <PremioNuovo premi={premi} messo={messo} chiudi={() => setPremi([])} />}
        {premi.length === 0 && compleanno && (
          <p>
            Happy birthday! <Link to="/shop">Your gift is in the shop</Link>
          </p>
        )}
        {premi.length === 0 && !compleanno && toccato && (
          <p>
            Hi, {utente.soprannome}! <Link to="/sid">Dress me up</Link>
          </p>
        )}
      </div>
      <button aria-label="Say hi to Sid" onClick={tocca}>
        <SidVivo sid={sidDi(progressi.mascotte, utente.sid)} gesto={gesto} suVivo={arriva} />
      </button>
    </div>
  )
}

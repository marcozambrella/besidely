// Come sta l'AI: accesa, spenta, o senza più richieste gratuite.
import { useEffect, useState } from 'react'
import { leggiStatoAI } from './api.ts'

export interface StatoAI {
  accesa: boolean
  quota_finita: boolean
}

/** Si richiede ogni volta che il pannello si apre: può cambiare dopo pochi minuti. */
export function useStatoAI(aperto: boolean): StatoAI | null {
  const [stato, setStato] = useState<StatoAI | null>(null)
  useEffect(() => {
    if (aperto) {
      leggiStatoAI().then(setStato, () => setStato(null)) // se il server non risponde lo dirà la domanda
    }
  }, [aperto])
  return stato
}

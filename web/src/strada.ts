// Come si arriva a una stanza da qualunque pagina: aprendola, entrando in una già aperta, rispondendo a una chiamata.
import { useLocation, useNavigate } from 'react-router'
import { creaStanza } from './api.ts'
import type { NuovaStanza } from './api.ts'

/** Viaggia nello stato della pagina, non nell'indirizzo: ricaricando si torna dentro. */
export interface Arrivo {
  dentro?: boolean // senza passare dalla porta: ha già scelto di entrare
  inVoce?: boolean // vuole subito parlare
  chiama?: string[] // chi far squillare appena entrati
  da?: string // la pagina a cui tornare uscendo
  idCorso?: string // la materia che ha scelto
}

export function useStrada() {
  const vai = useNavigate()
  const { pathname, state } = useLocation()
  let da = pathname
  if (pathname.startsWith('/room/')) {
    da = (state as Arrivo | null)?.da ?? '/rooms' // da una stanza all'altra si torna alla pagina di prima
  }

  function entra(codice: string, arrivo: Arrivo) {
    vai('/room/' + encodeURIComponent(codice), { state: { dentro: true, da, ...arrivo } })
  }

  /** Apre una stanza nuova, ci entra e fa squillare chi si vuole. Lancia ErroreServer. */
  async function apri(stanza: NuovaStanza, chiama: string[]) {
    const { codice } = await creaStanza(stanza)
    entra(codice, { inVoce: chiama.length > 0, chiama, idCorso: stanza.id_corso })
  }

  return { entra, apri }
}

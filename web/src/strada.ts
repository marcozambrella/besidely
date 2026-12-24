// Come si arriva a una stanza da qualunque pagina: aprendola, entrando in una già aperta, rispondendo a una chiamata.
import { useLocation, useNavigate } from 'react-router'
import { creaStanza, leggiStanza } from './api.ts'
import type { Amico, Gruppo, NuovaStanza } from './api.ts'

/** Viaggia nello stato della pagina, non nell'indirizzo: ricaricando si torna dentro. */
export interface Arrivo {
  dentro?: boolean // senza passare dalla porta: ha già scelto di entrare
  inVoce?: boolean // vuole subito parlare
  chiama?: string[] // chi far squillare appena entrati
  da?: string // la pagina a cui tornare uscendo
}

export function useStrada() {
  const vai = useNavigate()
  const { pathname, state } = useLocation()
  let da = pathname
  if (pathname.startsWith('/room')) {
    da = (state as Arrivo | null)?.da ?? '/friends' // da una stanza all'altra si torna alla pagina di prima
  }

  function entra(codice: string, arrivo: Arrivo) {
    vai('/room/' + encodeURIComponent(codice), { state: { dentro: true, da, ...arrivo } })
  }

  /** Apre una stanza nuova, ci entra e fa squillare chi si vuole. Lancia ErroreServer. */
  async function apri(stanza: NuovaStanza, chiama: string[]) {
    const { codice } = await creaStanza(stanza)
    entra(codice, { inVoce: chiama.length > 0, chiama })
  }

  return { entra, apri }
}

/** La stanza dove il gruppo sta già studiando. Il server non la dice: si guarda dove sono gli amici che ne fanno parte. */
export async function trovaStanzaDelGruppo(gruppo: Gruppo, amici: Amico[]): Promise<string | null> {
  for (const amico of amici) {
    const codice = amico.presenza.codice_stanza
    const compagno = gruppo.persone.some((persona) => persona.id === amico.id)
    if (!compagno || !codice) {
      continue
    }
    try {
      const riassunto = await leggiStanza(codice)
      if (riassunto.id_gruppo === gruppo.id) {
        return codice
      }
    } catch {
      // intanto si è chiusa
    }
  }
  return null
}

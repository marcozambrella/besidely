// Quello che Sid può mettersi: i premi della streak, che ha solo lui, e le cose della persona che stanno bene anche a lui.
import { premiVisti } from './api.ts'
import type { Mascotte, Oggetto, VestitiSid } from './api.ts'
import catalogo from './catalogo.json'
import type { SidDi } from './foto.ts'

export interface Premio extends Oggetto {
  giorni: number
}

export const PREMI: Premio[] = [] // nell'ordine del percorso
export const IN_COMUNE: Oggetto[] = []
for (const oggetto of catalogo as Oggetto[]) {
  if (oggetto.giorni !== undefined) {
    PREMI.push(oggetto as Premio)
  } else if (oggetto.anche_sid === true) {
    IN_COMUNE.push(oggetto)
  }
}

/** Il Sid di qualcuno, com'è oggi e con addosso quello che ha scelto. */
export function sidDi(mascotte: Mascotte, vestiti: VestitiSid): SidDi {
  return { sid: mascotte.livello, spento: mascotte.spenta, vestiti }
}

export function metteSid(vestiti: VestitiSid, oggetto: Oggetto, addosso: boolean): VestitiSid {
  return { ...vestiti, [oggetto.posto]: addosso ? oggetto.id : undefined }
}

/** I premi appena arrivati, dal primo del percorso. */
export function premiNuovi(ids: string[]): Premio[] {
  return PREMI.filter((premio) => ids.includes(premio.id))
}

/** Annunciati: non si ripetono. Se la rete non va si rivedranno, e non è un guaio. */
export function segnaVisti() {
  premiVisti().catch(() => {})
}

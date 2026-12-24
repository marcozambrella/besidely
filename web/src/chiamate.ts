// Le chiamate degli amici e il loro suono. Sta fuori da stanza.ts perché serve in ogni pagina, e là c'è LiveKit che pesa.
import { useEffect, useState } from 'react'
import { leggiInviti, rifiutaInvito } from './api.ts'
import type { Invito } from './api.ts'

const PAUSA_INVITI = 5000 // ogni quanto si chiede se qualcuno ci sta chiamando
const PAUSA_INVITI_NASCOSTA = 15_000 // con la scheda in secondo piano: il server gratuito ha poco processore

/** Qualche nota breve, senza scaricare niente. */
export function suona(note: number[]) {
  const contesto = new AudioContext()
  let quando = contesto.currentTime
  for (const nota of note) {
    const oscillatore = contesto.createOscillator()
    const volume = contesto.createGain()
    oscillatore.frequency.value = nota
    volume.gain.setValueAtTime(0.001, quando)
    volume.gain.exponentialRampToValueAtTime(0.25, quando + 0.02)
    volume.gain.exponentialRampToValueAtTime(0.001, quando + 0.6)
    oscillatore.connect(volume)
    volume.connect(contesto.destination)
    oscillatore.start(quando)
    oscillatore.stop(quando + 0.6)
    quando = quando + 0.2
  }
  setTimeout(() => contesto.close(), note.length * 200 + 1000)
}

/** Le chiamate che squillano per me, ovunque io sia nel sito. Da usare una volta sola, nella pagina più esterna. */
export function useInviti(collegato: boolean) {
  const [inviti, setInviti] = useState<Invito[]>([])

  useEffect(() => {
    if (!collegato) {
      return
    }
    let attuale = true
    let sveglia = 0
    async function chiedi() {
      try {
        const arrivati = await leggiInviti()
        if (attuale) {
          setInviti(arrivati)
        }
      } catch {
        // manca la rete: si riprova al prossimo giro
      }
      if (attuale) {
        sveglia = window.setTimeout(chiedi, document.hidden ? PAUSA_INVITI_NASCOSTA : PAUSA_INVITI)
      }
    }
    chiedi()
    return () => {
      attuale = false
      clearTimeout(sveglia)
      setInviti([])
    }
  }, [collegato])

  /** Smette di squillare subito. Per il server si accetta entrando nella stanza. */
  function accetta(codice: string) {
    setInviti((attuali) => attuali.filter((invito) => invito.codice !== codice))
  }

  async function rifiuta(codice: string) {
    accetta(codice)
    await rifiutaInvito(codice)
  }

  return { inviti, accetta, rifiuta }
}

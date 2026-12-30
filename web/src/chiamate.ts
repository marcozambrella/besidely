// Le chiamate degli amici, e i suoni di tutto il sito tranne la musica: si fanno qui con il browser, senza scaricare niente.
// Sta fuori da stanza.ts perché serve in ogni pagina, e là c'è LiveKit che pesa.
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

// ---------- I suoni leggeri: viaggio, pesca e premi ----------

export type Effetto = 'viaggio' | 'lancio' | 'abbocca' | 'tuffo' | 'trovato' | 'premio'

const ARPEGGIO = [523, 659, 784, 1047] // do mi sol do

let contesto: AudioContext | null = null // uno per tutti: i browser ne lasciano aprire pochi

/** Un suono piccolo. Si spengono tutti dal profilo, con "Soft sounds". */
export function effetto(quale: Effetto) {
  if (document.documentElement.dataset.suoni === 'no' || document.hidden) {
    return
  }
  // prima del primo tocco il browser non fa suonare niente, e poi suonerebbe tutto insieme. Safari fino al 16.3 non sa
  // dire se c'è stato: lì si sta zitti
  if (navigator.userActivation?.hasBeenActive !== true) {
    return
  }
  if (contesto === null) {
    contesto = new AudioContext()
  }
  contesto.resume()
  const adesso = contesto.currentTime
  if (quale === 'viaggio') {
    soffio(contesto, adesso, 1.2, 260, 620, 0.09)
  } else if (quale === 'lancio') {
    soffio(contesto, adesso, 0.35, 900, 2200, 0.05)
    goccia(contesto, adesso + 1.1, 620, 0.12) // il galleggiante tocca l'acqua
  } else if (quale === 'abbocca') {
    goccia(contesto, adesso, 480, 0.12)
    goccia(contesto, adesso + 0.16, 560, 0.14)
    goccia(contesto, adesso + 0.3, 660, 0.14)
  } else if (quale === 'tuffo') {
    soffio(contesto, adesso, 0.7, 1600, 420, 0.12)
  } else if (quale === 'trovato') {
    campanella(contesto, adesso, ARPEGGIO[0], 0.07)
    campanella(contesto, adesso + 0.1, ARPEGGIO[2], 0.07)
  } else {
    for (let posto = 0; posto < ARPEGGIO.length; posto++) {
      campanella(contesto, adesso + posto * 0.11, ARPEGGIO[posto], 0.08)
    }
  }
}

/** Aria che passa: un fruscio che sale e scende, e intanto cambia tono. */
function soffio(audio: AudioContext, quando: number, lungo: number, da: number, a: number, forte: number) {
  const fruscio = audio.createBuffer(1, audio.sampleRate * lungo, audio.sampleRate)
  const punti = fruscio.getChannelData(0)
  for (let punto = 0; punto < punti.length; punto++) {
    punti[punto] = Math.random() * 2 - 1
  }
  const fonte = audio.createBufferSource()
  fonte.buffer = fruscio
  const filtro = audio.createBiquadFilter()
  filtro.type = 'bandpass'
  filtro.Q.value = 0.8
  filtro.frequency.setValueAtTime(da, quando)
  filtro.frequency.linearRampToValueAtTime(a, quando + lungo)
  const volume = audio.createGain()
  volume.gain.setValueAtTime(0, quando)
  volume.gain.linearRampToValueAtTime(forte, quando + lungo * 0.4)
  volume.gain.linearRampToValueAtTime(0, quando + lungo)
  fonte.connect(filtro).connect(volume).connect(audio.destination)
  fonte.start(quando)
}

/** Una goccia: un tono corto che scivola in giù. */
function goccia(audio: AudioContext, quando: number, tono: number, forte: number) {
  const oscillatore = audio.createOscillator()
  oscillatore.frequency.setValueAtTime(tono, quando)
  oscillatore.frequency.exponentialRampToValueAtTime(tono * 0.4, quando + 0.12)
  svanisce(audio, oscillatore, quando, 0.14, forte)
}

/** Una nota tonda, come un carillon. */
function campanella(audio: AudioContext, quando: number, tono: number, forte: number) {
  const oscillatore = audio.createOscillator()
  oscillatore.type = 'triangle'
  oscillatore.frequency.value = tono
  svanisce(audio, oscillatore, quando, 0.9, forte)
}

function svanisce(audio: AudioContext, fonte: OscillatorNode, quando: number, lungo: number, forte: number) {
  const volume = audio.createGain()
  volume.gain.setValueAtTime(0.0001, quando)
  volume.gain.exponentialRampToValueAtTime(forte, quando + 0.015)
  volume.gain.exponentialRampToValueAtTime(0.0001, quando + lungo)
  fonte.connect(volume).connect(audio.destination)
  fonte.start(quando)
  fonte.stop(quando + lungo)
}

// ---------- Le chiamate ----------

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

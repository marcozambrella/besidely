// La musica per studiare e i suoni del posto: ognuno sceglie i suoi e li sente solo lui, il server non lo sa.
// La musica parte spenta e i brani si scaricano quando si scelgono. I suoni del posto partono da soli, piano.
import { useEffect, useRef, useState } from 'react'

export type Brano = 'niente' | 'winter_blues' | 'first_snow'

export const NOMI_BRANI: Record<Brano, string> = {
  niente: 'No music',
  winter_blues: 'Winter Blues (lofi)',
  first_snow: 'First Snow (lofi)',
}

const VOLUME_INIZIALE = 0.5
const SOTTO_LE_VOCI = 0.2 // quanta musica resta mentre qualcuno parla
const PAUSA_ASCOLTO = 200 // millisecondi tra un controllo e l'altro
const CODA_VOCE = 1500 // si aspetta un po' prima di rialzare, o la musica salirebbe a ogni respiro

// ---------- Il lettore ----------

/** Suona un brano alla volta. Il volume passa da qui perché iPhone e iPad ignorano quello di <audio>. */
class Lettore {
  private contesto = new AudioContext()
  private volume = this.contesto.createGain() // scelto dalla persona
  private voci = this.contesto.createGain() // scende quando qualcuno parla
  private scelto: Brano = 'niente'
  private audio: HTMLAudioElement | null = null

  constructor() {
    this.volume.connect(this.voci)
    this.voci.connect(this.contesto.destination)
  }

  async suona(brano: Brano) {
    this.ferma()
    this.scelto = brano
    await this.contesto.resume()
    if (this.scelto !== brano || brano === 'niente') {
      return // nel frattempo ne è stato scelto un altro
    }
    this.audio = new Audio('/musica/' + brano + '.mp3')
    this.audio.loop = true
    this.contesto.createMediaElementSource(this.audio).connect(this.volume)
    await this.audio.play()
  }

  ferma() {
    if (this.audio !== null) {
      this.audio.pause()
      this.audio.src = '' // interrompe anche lo scaricamento
      this.audio = null
    }
  }

  regola(volume: number, sottoLeVoci: boolean) {
    const adesso = this.contesto.currentTime
    this.volume.gain.setTargetAtTime(volume * volume, adesso, 0.05) // al quadrato: così lo sente l'orecchio
    this.voci.gain.setTargetAtTime(sottoLeVoci ? SOTTO_LE_VOCI : 1, adesso, 0.15)
  }

  chiudi() {
    this.ferma()
    this.contesto.close()
  }
}

/** La musica di chi usa questo sito. Si parte senza, e finisce uscendo dalla stanza o se il server ci manda via. */
export function useMusica(qualcunoParla: () => boolean, nellaStanza: boolean) {
  const [brano, setBrano] = useState<Brano>('niente')
  const [volume, setVolume] = useState(VOLUME_INIZIALE)
  const lettore = useRef<Lettore | null>(null)
  const ascolta = useRef(qualcunoParla)

  useEffect(() => {
    ascolta.current = qualcunoParla
  })

  useEffect(() => {
    if (brano === 'niente' || !nellaStanza) {
      return
    }
    let ultimaVoce = -CODA_VOCE
    function controlla() {
      if (ascolta.current()) {
        ultimaVoce = performance.now()
      }
      lettore.current!.regola(volume, performance.now() - ultimaVoce < CODA_VOCE)
    }
    controlla()
    const battito = setInterval(controlla, PAUSA_ASCOLTO)
    return () => clearInterval(battito)
  }, [brano, volume, nellaStanza])

  useEffect(() => {
    return () => {
      lettore.current?.chiudi()
      lettore.current = null
    }
  }, [nellaStanza])

  /** Va chiamata da un tocco, altrimenti il browser non fa partire il brano. */
  async function scegli(nuovo: Brano) {
    if (lettore.current === null) {
      lettore.current = new Lettore()
    }
    setBrano(nuovo)
    try {
      await lettore.current.suona(nuovo)
    } catch (guasto) {
      if (guasto instanceof DOMException && guasto.name === 'AbortError') {
        return // nel frattempo ne è stato scelto un altro
      }
      setBrano('niente')
      throw guasto
    }
  }

  return { brano, volume, setVolume, scegli }
}

// ---------- I suoni del posto ----------

const POSTO_SCELTA = 'besidely_suoni' // nel browser: 'accesi' o 'spenti'. Finché non c'è, non si è ancora chiesto
const PIANO = 0.25 // quanto forti: stanno sotto alla musica
const IN_CHIAMATA = 0.4 // quanto ne resta durante una chiamata, anche se nessuno parla
const PRIMA_DI_CHIEDERE = 60000 // millisecondi di ascolto
const PER_RISPONDERE = 20000 // poi la domanda se ne va da sola e i suoni restano
// Ogni file è un giro di 40 secondi, con un pezzetto in più in testa e in coda: qualunque cosa ci metta l'mp3 davanti,
// tornando indietro di un giro esatto non si sente lo stacco.
const INIZIO_GIRO = 0.2
const FINE_GIRO = 40.2

function leggiScelta(): string | null {
  try {
    return localStorage.getItem(POSTO_SCELTA)
  } catch {
    return null
  }
}

function ricorda(accesi: boolean) {
  try {
    localStorage.setItem(POSTO_SCELTA, accesi ? 'accesi' : 'spenti')
  } catch {
    // vietato dal browser: si richiederà la prossima volta
  }
}

// Col dito vale quando si alza, non quando si appoggia: con il solo pointerdown su iPhone i suoni non partirebbero mai
const TOCCHI = ['pointerdown', 'pointerup', 'click', 'keydown']

class SuonoDelPosto {
  private contesto = new AudioContext()
  private volume = this.contesto.createGain()
  private partito = false // il file è arrivato e gira

  constructor() {
    this.volume.gain.value = 0
    this.volume.connect(this.contesto.destination)
    for (const tocco of TOCCHI) {
      document.addEventListener(tocco, this.sveglia)
    }
  }

  /** Aprendo la stanza da un link il browser tace finché non si tocca qualcosa. */
  private sveglia = () => {
    this.contesto.resume()
  }

  async suona(luogo: string) {
    const risposta = await fetch('/suoni/' + luogo + '.mp3')
    const suono = await this.contesto.decodeAudioData(await risposta.arrayBuffer())
    const sorgente = this.contesto.createBufferSource()
    sorgente.buffer = suono
    sorgente.loop = true
    sorgente.loopStart = INIZIO_GIRO
    sorgente.loopEnd = FINE_GIRO
    sorgente.connect(this.volume)
    sorgente.start(0, INIZIO_GIRO)
    this.partito = true
  }

  siSente(): boolean {
    return this.partito && this.contesto.state === 'running'
  }

  regola(volume: number) {
    this.volume.gain.setTargetAtTime(volume, this.contesto.currentTime, 0.4)
  }

  chiudi() {
    for (const tocco of TOCCHI) {
      document.removeEventListener(tocco, this.sveglia)
    }
    this.contesto.close()
  }
}

/** La piazza, gli uccelli, il camino: girano finché si sta nella stanza. "chiede" è vero quando è ora di domandare. */
export function useSuoni(luogo: string | null, qualcunoParla: () => boolean, inChiamata: boolean) {
  const [accesi, setAccesi] = useState(() => leggiScelta() !== 'spenti')
  const [chiede, setChiede] = useState(false)
  const [sulTasto, setSulTasto] = useState(false) // chi è sul tasto con la tastiera non se lo vede sparire sotto
  const adesso = useRef({ qualcunoParla, inChiamata })

  useEffect(() => {
    adesso.current = { qualcunoParla, inChiamata }
  })

  useEffect(() => {
    if (luogo === null || !accesi) {
      return
    }
    const suono = new SuonoDelPosto()
    suono.suona(luogo).catch(() => undefined) // sono un di più: se il file non arriva si studia in silenzio
    let ultimaVoce = -CODA_VOCE
    let ascoltati = 0
    const battito = setInterval(() => {
      let quanto = PIANO
      if (adesso.current.inChiamata) {
        quanto = quanto * IN_CHIAMATA
      }
      if (adesso.current.qualcunoParla()) {
        ultimaVoce = performance.now()
      }
      if (performance.now() - ultimaVoce < CODA_VOCE) {
        quanto = quanto * SOTTO_LE_VOCI
      }
      // "Soft sounds" spento nelle impostazioni. Con la scheda nascosta invece restano, come la musica: chi studia ha
      // spesso il libro in un'altra scheda
      const zitto = document.documentElement.dataset.suoni === 'no'
      if (zitto) {
        quanto = 0
      }
      suono.regola(quanto)
      if (suono.siSente() && !zitto) {
        ascoltati += PAUSA_ASCOLTO
      }
      if (ascoltati === PRIMA_DI_CHIEDERE && leggiScelta() === null) {
        setChiede(true)
        ricorda(true) // si chiede una volta sola, anche a chi non risponde
      }
    }, PAUSA_ASCOLTO)
    return () => {
      clearInterval(battito)
      suono.chiudi()
    }
  }, [luogo, accesi])

  useEffect(() => {
    if (!chiede || sulTasto) {
      return
    }
    const sveglia = setTimeout(() => setChiede(false), PER_RISPONDERE)
    return () => clearTimeout(sveglia)
  }, [chiede, sulTasto])

  function scegli(nuovo: boolean) {
    setAccesi(nuovo)
    setChiede(false)
    setSulTasto(false)
    ricorda(nuovo)
  }

  return { accesi, chiede, scegli, setSulTasto }
}

// La musica per studiare: ognuno sceglie la sua e la sente solo lui, il server non lo sa.
// I brani si scaricano quando si scelgono.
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

/** La musica di chi usa questo sito. Si parte senza, e finisce uscendo dalla stanza. */
export function useMusica(qualcunoParla: () => boolean) {
  const [brano, setBrano] = useState<Brano>('niente')
  const [volume, setVolume] = useState(VOLUME_INIZIALE)
  const lettore = useRef<Lettore | null>(null)
  const ascolta = useRef(qualcunoParla)

  useEffect(() => {
    ascolta.current = qualcunoParla
  })

  useEffect(() => {
    if (brano === 'niente') {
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
  }, [brano, volume])

  useEffect(() => {
    return () => {
      lettore.current?.chiudi()
      lettore.current = null
    }
  }, [])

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

// Quello che serve a tutte le scene 3D: dove stanno i modelli, e come una foto o un video diventano una superficie.
import { useEffect, useState } from 'react'
import { SRGBColorSpace, TextureLoader, VideoTexture } from 'three'
import type { Texture } from 'three'

export function indirizzoModello(nome: string): string {
  return '/modelli/' + nome + '.glb'
}

export function useImmagine(indirizzo: string): Texture | null {
  const [immagine, setImmagine] = useState<Texture | null>(null)
  useEffect(() => {
    let attuale = true
    const nuova = new TextureLoader().load(indirizzo, () => {
      nuova.colorSpace = SRGBColorSpace
      if (attuale) {
        setImmagine(nuova)
      }
    })
    return () => {
      attuale = false
      nuova.dispose()
    }
  }, [indirizzo])
  return immagine
}

export function useVideo(flusso: MediaStream | null): VideoTexture | null {
  const [immagine, setImmagine] = useState<VideoTexture | null>(null)
  useEffect(() => {
    if (flusso === null) {
      return
    }
    const video = document.createElement('video')
    video.srcObject = flusso
    video.muted = true
    video.playsInline = true
    const nuova = new VideoTexture(video)
    nuova.colorSpace = SRGBColorSpace
    video.onloadeddata = () => setImmagine(nuova)
    video.play().catch(() => {
      // il video si è già fermato: resta lo schermo spento
    })
    return () => {
      video.srcObject = null
      nuova.dispose()
      setImmagine(null)
    }
  }, [flusso])
  return immagine
}

// l'oggetto numero 1 della stanza sta sul nodo oggetto_1 del luogo, e così via
export const OGGETTI_STANZA = [
  'tappeto',
  'lampada',
  'pianta',
  'poster',
  'libreria',
  'pouf',
  'orologio',
  'lucine',
  'mappamondo',
  'coperta',
  'giradischi',
  'acquario',
]

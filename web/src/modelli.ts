// Quello che serve a tutte le scene 3D: dove stanno i modelli, e come una foto o un video diventano una superficie.
import { useEffect, useState } from 'react'
import { SRGBColorSpace, TextureLoader, VideoTexture } from 'three'
import type { Texture } from 'three'

export function indirizzoModello(nome: string): string {
  return '/modelli/' + nome + '.glb'
}

/** Da 0 a 1 passando un po' oltre: le cose sembrano saltare fuori. */
export function salta(quota: number): number {
  const t = Math.min(Math.max(quota, 0), 1) - 1
  return 1 + 2.7 * t * t * t + 1.7 * t * t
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

// Quello che serve a tutte le scene 3D: dove stanno i modelli, e come una foto o un video diventano una superficie.
import { useEffect, useState } from 'react'
import { SRGBColorSpace, TextureLoader, VideoTexture } from 'three'
import type { InstancedMesh, Material, Texture } from 'three'

// l'impronta di ogni file, calcolata in vite.config.ts. Le prove non usano quella configurazione e non ce l'hanno
const VERSIONI: Record<string, string> = import.meta.env.VERSIONI_MODELLI ?? {}

/** Tutti i modelli si chiedono con questa: se un file cambia, cambia anche l'indirizzo e il browser lo riscarica. */
export function indirizzoModello(nome: string): string {
  const indirizzo = '/modelli/' + nome + '.glb'
  const versione = VERSIONI[nome]
  if (versione === undefined) {
    return indirizzo
  }
  return indirizzo + '?v=' + versione
}

/** Da 0 a 1 passando un po' oltre: le cose sembrano saltare fuori. */
export function salta(quota: number): number {
  const t = Math.min(Math.max(quota, 0), 1) - 1
  return 1 + 2.7 * t * t * t + 1.7 * t * t
}

/** Via dalla scheda grafica una forma ripetuta tante volte, con il suo materiale. */
export function liberaCopie(maglia: InstancedMesh) {
  maglia.geometry.dispose()
  const materiale = maglia.material as Material
  materiale.dispose()
  maglia.dispose()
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

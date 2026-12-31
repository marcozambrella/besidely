// La tela delle scene 3D piccole che stanno nelle pagine. Accenderne una ferma tutto il resto due volte: un decimo di
// secondo per la tela, e molto di più la prima volta che la scheda grafica prepara i suoi programmi. Da qui le due attese.
import { useEffect, useState } from 'react'
import { Canvas, useThree } from '@react-three/fiber'
import type { CanvasProps, RootState } from '@react-three/fiber'
import type { Camera, Mesh, Object3D, Scene, WebGLRenderer } from 'three'
import { useArrivati } from './viaggio.ts'

const ATTESA_MASSIMA = 3000 // millisecondi

interface Proprieta extends CanvasProps {
  preparata: boolean // lo dice Prepara, che va messa accanto ai modelli
}

/** Si accende a viaggio finito, e disegna solo quando i programmi sono pronti. */
export function TelaDiPagina({ preparata, children, ...tela }: Proprieta) {
  const arrivati = useArrivati()
  const [guasta, setGuasta] = useState(false)
  if (guasta) {
    // la tela sarebbe tutta bianca: se ne occupa il Riparo che ogni scena ha intorno
    throw new Error('la scheda grafica ha perso la scena')
  }
  if (!arrivati) {
    return null
  }
  function sorveglia({ gl }: RootState) {
    gl.domElement.addEventListener('webglcontextlost', () => setGuasta(true))
    if (gl.getContext().isContextLost()) {
      setGuasta(true) // l'avviso è passato prima che lo si ascoltasse
    }
  }
  return (
    <Canvas {...tela} frameloop={preparata ? 'always' : 'never'} onCreated={sorveglia}>
      {children}
    </Canvas>
  )
}

/** Un pezzo alla volta: tutti insieme terrebbero occupata la scheda grafica, e con lei la pagina, per mezzo secondo. */
async function preparaProgrammi(gl: WebGLRenderer, scena: Scene, camera: Camera, chiusura: AbortSignal) {
  const pezzi: Object3D[] = []
  scena.traverse((nodo) => {
    if ((nodo as Mesh).isMesh) {
      pezzi.push(nodo)
    }
  })
  for (const pezzo of pezzi) {
    if (chiusura.aborted) {
      return // la pagina non c'è più, e nemmeno chi disegna
    }
    await gl.compileAsync(pezzo, camera, scena)
  }
}

/** Va dentro Suspense, accanto ai modelli: fa preparare i programmi della scena mentre la pagina continua a muoversi. */
export function Prepara({ suPreparata }: { suPreparata: () => void }) {
  const gl = useThree((stato) => stato.gl)
  const scena = useThree((stato) => stato.scene)
  const camera = useThree((stato) => stato.camera)
  useEffect(() => {
    // senza questa non si sa quando un programma è pronto, e three aspetterebbe per niente a ogni pezzo
    if (!gl.extensions.has('KHR_parallel_shader_compile')) {
      suPreparata()
      return
    }
    const chiusura = new AbortController()
    function disegna() {
      clearTimeout(scadenza)
      if (!chiusura.signal.aborted) {
        suPreparata()
      }
    }
    // anche dopo un guasto, o se la scheda grafica non risponde più: una scena lenta è meglio di nessuna scena
    const scadenza = setTimeout(disegna, ATTESA_MASSIMA)
    preparaProgrammi(gl, scena, camera, chiusura.signal).then(disegna, disegna)
    return () => {
      chiusura.abort()
      clearTimeout(scadenza)
    }
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [])
  return null
}

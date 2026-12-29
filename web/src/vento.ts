// Il vento tra le piante di un luogo: erba, fiori, chiome, bandiere. Le muove la scheda grafica, tutte insieme.
import type { Mesh, MeshStandardMaterial, Object3D } from 'three'

/** L'ora del vento, in secondi: la leggono tutte le piante. Ferma l'ora, fermo il vento. */
export const orologio = { value: 0 }

/** Le piante del luogo (il nodo "vento") si piegano un po', di più in alto. */
export function mettiVento(scena: Object3D) {
  const piante = scena.getObjectByName('vento')
  piante?.traverse((nodo) => {
    const maglia = nodo as Mesh
    if (!maglia.isMesh || maglia.userData.vento === true) {
      return
    }
    maglia.userData.vento = true
    const materiale = (maglia.material as MeshStandardMaterial).clone()
    // i fili d'erba sono più stretti di un punto dell'immagine della sera: prenderebbero la luce di chi hanno accanto
    materiale.emissiveMap = null
    materiale.emissiveIntensity = 0
    materiale.onBeforeCompile = (programma) => {
      programma.uniforms.orologio = orologio
      programma.vertexShader = programma.vertexShader
        .replace('#include <common>', '#include <common>\nuniform float orologio;')
        .replace(
          '#include <begin_vertex>',
          `#include <begin_vertex>
          vec4 dove = modelMatrix * vec4(transformed, 1.0);
          float onda = sin(orologio * 0.9 + dove.x * 0.7 + dove.z * 0.5);
          onda += 0.4 * sin(orologio * 2.1 + dove.x * 4.0 + dove.z * 3.0);
          transformed.x += 0.05 * sqrt(max(dove.y, 0.0)) * onda / length(modelMatrix[0].xyz);`,
        )
    }
    materiale.customProgramCacheKey = () => 'vento'
    maglia.material = materiale
  })
}

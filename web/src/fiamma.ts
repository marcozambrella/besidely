// I colori di Sid acceso. Nel modello ogni punto sa solo quanto è in alto: i colori, dai piedi alla punta, si mettono qui.
// Così una fiamma di un altro colore non è un altro modello.
import { Color, DataTexture, LinearFilter, SRGBColorSpace } from 'three'
import type { Mesh, MeshStandardMaterial, Object3D } from 'three'

type DueColori = [string, string] // in basso, in alto

const VISO: DueColori = ['#ffe27a', '#fffbe6']
const FIAMME: Record<string, DueColori> = {
  allegro: ['#ff6a0a', '#ffdf1c'],
  sgargiante: ['#f8400f', '#ffdc18'],
}

const RIGHE = 64
const strisce = new Map<string, DataTexture>() // si fanno una volta sola, e così pure i materiali: chi va via non lascia niente
const materiali = new Map<string, MeshStandardMaterial>()

/** Una striscia di colore, da un estremo all'altro senza spigoli. */
function sfuma([basso, alto]: DueColori): DataTexture {
  const chiave = basso + alto
  const pronta = strisce.get(chiave)
  if (pronta !== undefined) {
    return pronta
  }
  const punti = new Uint8Array(RIGHE * 4)
  const colore = new Color()
  for (let riga = 0; riga < RIGHE; riga++) {
    const su = 1 - riga / (RIGHE - 1) // nei modelli le immagini partono dall'alto
    colore.set(basso).lerp(new Color(alto), su * su * (3 - 2 * su))
    const numero = colore.getHex(SRGBColorSpace)
    punti.set([(numero >> 16) & 255, (numero >> 8) & 255, numero & 255, 255], riga * 4)
  }
  const striscia = new DataTexture(punti, 1, RIGHE)
  striscia.colorSpace = SRGBColorSpace
  striscia.magFilter = LinearFilter
  striscia.minFilter = LinearFilter
  striscia.needsUpdate = true
  strisce.set(chiave, striscia)
  return striscia
}

function colorato(materiale: MeshStandardMaterial, dueColori: DueColori): MeshStandardMaterial {
  const chiave = materiale.uuid + dueColori.join()
  let mio = materiali.get(chiave)
  if (mio === undefined) {
    mio = materiale.clone()
    mio.color.set('#ffffff')
    mio.map = sfuma(dueColori)
    materiali.set(chiave, mio)
  }
  return mio
}

const GRIGIO = 'gl_FragColor.rgb = vec3(dot(gl_FragColor.rgb, vec3(0.3, 0.6, 0.1)));'

/** Spegne i colori di tutto quello che c'è, vestiti compresi, e lascia luci e ombre. Ridà la funzione per riaccenderli. */
export function ingrigia(corpo: Object3D): () => void {
  const prima: [Mesh, Mesh['material']][] = []
  corpo.traverse((nodo) => {
    const maglia = nodo as Mesh
    if (!maglia.isMesh) {
      return
    }
    const colorato = maglia.material as MeshStandardMaterial
    const chiave = colorato.uuid + 'grigio'
    let spento = materiali.get(chiave)
    if (spento === undefined) {
      spento = colorato.clone()
      spento.onBeforeCompile = (programma) => {
        programma.fragmentShader = programma.fragmentShader.replace(
          '#include <tonemapping_fragment>',
          '#include <tonemapping_fragment>\n' + GRIGIO,
        )
      }
      spento.customProgramCacheKey = () => 'grigio'
      materiali.set(chiave, spento)
    }
    prima.push([maglia, colorato])
    maglia.material = spento
  })
  return () => {
    for (const [maglia, colorato] of prima) {
      maglia.material = colorato
    }
  }
}

/** Dà i colori alla fiamma e alla goccia del viso. `stato`: "allegro" o "sgargiante". */
export function coloraFiamma(corpo: Object3D, stato: string) {
  const colori: Record<string, DueColori> = { fiamma: FIAMME[stato], goccia: VISO }
  corpo.traverse((nodo) => {
    const maglia = nodo as Mesh
    if (!maglia.isMesh) {
      return
    }
    const materiale = maglia.material as MeshStandardMaterial
    const dueColori = colori[materiale.name]
    if (dueColori !== undefined) {
      maglia.material = colorato(materiale, dueColori)
    }
  })
}

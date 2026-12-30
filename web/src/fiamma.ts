// I colori di Sid acceso. Nel modello ogni punto sa solo quanto è in alto: i colori, dai piedi alla punta, si mettono qui.
// Così una fiamma di un altro colore non è un altro modello.
import { Color, DataTexture, LinearFilter, MirroredRepeatWrapping, SRGBColorSpace } from 'three'
import type { Mesh, MeshStandardMaterial, Object3D } from 'three'

type Colori = string[] // dal basso verso l'alto: due o più

type Disegno = 'stelle' | 'crepe'

interface Fiamma {
  corpo: Colori
  viso: Colori // la goccia chiara
  veli?: [Colori, Colori] // dello stile a strati, quando non vanno bene quelli ricavati dal corpo
  disegno?: Disegno
}

const VISO = ['#ffe27a', '#fffbe6']
/** "allegro" e "sgargiante" sono le sue, che cambiano con la streak; poi quelle da sbloccare e quelle in vendita. */
const FIAMME: Record<string, Fiamma> = {
  allegro: { corpo: ['#ff6a0a', '#ffdf1c'], viso: VISO },
  sgargiante: { corpo: ['#f8400f', '#ffdc18'], viso: VISO },
  fiamma_rosa: { corpo: ['#f23f6d', '#ffb59c'], viso: ['#ffd2c4', '#fff5f0'] },
  fiamma_blu: { corpo: ['#1b57e0', '#6fe0ff'], viso: ['#bfe8ff', '#f4fcff'] },
  fiamma_dorata: { corpo: ['#d98a00', '#fff07a'], viso: ['#fff0a8', '#fffdf0'] },
  fiamma_notte: { corpo: ['#2c1478', '#9a5cff'], viso: ['#d8c6ff', '#f7f1ff'], disegno: 'stelle' },
  fiamma_aurora: { corpo: ['#12c48b', '#2f86f0', '#a24bea'], viso: ['#c6fbe6', '#f3fffb'] },
  fiamma_ciliegia: { corpo: ['#a30d26', '#ff4b57'], viso: ['#ffc4ca', '#fff3f2'] },
  fiamma_menta: { corpo: ['#0fa37f', '#b4f5d0'], viso: ['#d6fbe8', '#f6fffa'] },
  fiamma_neve: { corpo: ['#8fbfe6', '#ffffff'], viso: ['#dff0fc', '#ffffff'] },
  fiamma_tramonto: { corpo: ['#5b2a9d', '#ef4f7b', '#ffb03a'], viso: ['#ffd9b8', '#fff6ea'] },
  fiamma_lava: {
    corpo: ['#1f1416', '#43201a'],
    viso: ['#ffc777', '#fff0cf'],
    veli: [
      ['#c2300a', '#f2660f'],
      ['#ff8a1a', '#ffce47'],
    ],
    disegno: 'crepe',
  },
}

const RIGHE = 64
const strisce = new Map<string, DataTexture>() // si fanno una volta sola, e così pure i materiali: chi va via non lascia niente
const materiali = new Map<string, MeshStandardMaterial>()

/** Una striscia di colore, da un estremo all'altro senza spigoli. */
function sfuma(colori: Colori): DataTexture {
  const chiave = colori.join()
  const pronta = strisce.get(chiave)
  if (pronta !== undefined) {
    return pronta
  }
  const punti = new Uint8Array(RIGHE * 4)
  const colore = new Color()
  for (let riga = 0; riga < RIGHE; riga++) {
    const su = 1 - riga / (RIGHE - 1) // nei modelli le immagini partono dall'alto
    const tratto = Math.min(Math.floor(su * (colori.length - 1)), colori.length - 2)
    const quanto = su * (colori.length - 1) - tratto
    colore.set(colori[tratto]).lerp(new Color(colori[tratto + 1]), quanto * quanto * (3 - 2 * quanto))
    const numero = colore.getHex(SRGBColorSpace)
    punti.set([(numero >> 16) & 255, (numero >> 8) & 255, numero & 255, 255], riga * 4)
  }
  const striscia = new DataTexture(punti, 1, RIGHE)
  striscia.colorSpace = SRGBColorSpace
  striscia.magFilter = LinearFilter
  striscia.minFilter = LinearFilter
  striscia.wrapT = MirroredRepeatWrapping // l'aurora scorre
  striscia.needsUpdate = true
  strisce.set(chiave, striscia)
  return striscia
}

// Il cielo si divide in cubetti e in uno ogni tanto c'è un puntino: con la posizione da fermo le stelle seguono il corpo
const STELLE = `#include <map_fragment>
  vec3 cubetto = floor(vPunto * 21.0);
  float caso = fract(sin(dot(cubetto, vec3(12.99, 78.23, 37.72))) * 43758.55);
  float lontano = length(fract(vPunto * 21.0) - 0.5);
  float stella = step(0.87, caso) * smoothstep(0.36, 0.16, lontano);
  diffuseColor.rgb = mix(diffuseColor.rgb, vec3(1.0, 0.93, 0.7), stella);`

// La roccia si divide in scaglie: il bordo tra una e l'altra è dove i due centri più vicini sono lontani uguale. Lì c'è
// una crepa accesa, qua larga e là quasi chiusa, e intorno la roccia è rovente
const CREPE = `#include <map_fragment>
  vec3 posto = vPunto * 7.5;
  float vicino = 9.0;
  float secondo = 9.0;
  for (int x = -1; x <= 1; x++) for (int y = -1; y <= 1; y++) for (int z = -1; z <= 1; z++) {
    vec3 scaglia = floor(posto) + vec3(x, y, z);
    vec3 dove = vec3(dot(scaglia, vec3(12.99, 78.23, 37.72)), dot(scaglia, vec3(39.35, 11.14, 83.16)), dot(scaglia, vec3(73.16, 52.24, 9.15)));
    float lontano = distance(posto, scaglia + 0.15 + 0.7 * fract(sin(dove) * 43758.55));
    if (lontano < vicino) { secondo = vicino; vicino = lontano; } else if (lontano < secondo) { secondo = lontano; }
  }
  float larga = 0.65 + 0.35 * sin(vPunto.x * 13.0 + 1.0) * sin(vPunto.y * 11.0 + vPunto.z * 9.0);
  float rovente = pow(smoothstep(0.42 * larga, 0.0, secondo - vicino), 2.0);
  float crepa = smoothstep(0.1 * larga, 0.02, secondo - vicino);
  diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.7, 0.05, 0.0), 0.8 * rovente);
  diffuseColor.rgb = mix(diffuseColor.rgb, vec3(1.0, 0.3, 0.01), crepa);`
const ACCESE = `#include <emissivemap_fragment>
  totalEmissiveRadiance += vec3(0.3, 0.02, 0.0) * rovente + vec3(0.35, 0.13, 0.0) * crepa;`

function conDisegno(materiale: MeshStandardMaterial, disegno: Disegno) {
  materiale.onBeforeCompile = (programma) => {
    programma.vertexShader = programma.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vPunto;')
      .replace(
        '#include <skinning_vertex>',
        '#include <skinning_vertex>\nvPunto = position / 40000.0;', // nel file i numeri vanno da 0 a 65535: così sono metri
      )
    programma.fragmentShader = programma.fragmentShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vPunto;')
      .replace('#include <map_fragment>', disegno === 'stelle' ? STELLE : CREPE)
    if (disegno === 'crepe') {
      programma.fragmentShader = programma.fragmentShader.replace('#include <emissivemap_fragment>', ACCESE)
    }
  }
  materiale.customProgramCacheKey = () => disegno
}

function colorato(materiale: MeshStandardMaterial, colori: Colori, disegno?: Disegno): MeshStandardMaterial {
  const chiave = materiale.uuid + colori.join()
  let mio = materiali.get(chiave)
  if (mio === undefined) {
    mio = materiale.clone()
    mio.color.set('#ffffff')
    mio.map = sfuma(colori)
    if (disegno !== undefined) {
      conDisegno(mio, disegno)
    }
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
      const disegna = colorato.onBeforeCompile // le stelle ci sono anche in grigio
      spento.onBeforeCompile = (programma, scheda) => {
        disegna(programma, scheda)
        programma.fragmentShader = programma.fragmentShader.replace(
          '#include <tonemapping_fragment>',
          '#include <tonemapping_fragment>\n' + GRIGIO,
        )
      }
      const primaDi = colorato.customProgramCacheKey()
      spento.customProgramCacheKey = () => 'grigio ' + primaDi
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

function mescola(uno: string, altro: string, quanto: number): string {
  return '#' + new Color(uno).lerp(new Color(altro), quanto).getHexString()
}

/** L'aurora cambia piano: i suoi colori salgono lungo il corpo. */
export function muoviAurora(tempo: number) {
  sfuma(FIAMME.fiamma_aurora.corpo).offset.y = tempo * 0.045
}

/** Dà i colori alla fiamma e alla goccia del viso. Lo stato "assonnato" è un altro modello, che i colori li ha già. */
export function coloraFiamma(corpo: Object3D, quale: string) {
  const fiamma = FIAMME[quale]
  const basso = fiamma.corpo[0]
  const alto = fiamma.corpo[fiamma.corpo.length - 1]
  const colori: Record<string, Colori> = {
    fiamma: fiamma.corpo,
    goccia: fiamma.viso,
    // lo stile a strati: dietro la testa più scura, davanti due veli sempre più chiari
    fiamma_scura: ['#' + new Color(basso).multiplyScalar(0.72).getHexString(), mescola(basso, alto, 0.15)],
    velo_1: fiamma.veli?.[0] ?? [mescola(basso, alto, 0.12), mescola(basso, alto, 0.6)],
    velo_2: fiamma.veli?.[1] ?? [mescola(basso, alto, 0.6), alto],
  }
  corpo.traverse((nodo) => {
    const maglia = nodo as Mesh
    if (!maglia.isMesh) {
      return
    }
    const materiale = maglia.material as MeshStandardMaterial
    if (colori[materiale.name] !== undefined) {
      const disegno = materiale.name.startsWith('fiamma') ? fiamma.disegno : undefined // il viso resta pulito
      maglia.material = colorato(materiale, colori[materiale.name], disegno)
    }
  })
}

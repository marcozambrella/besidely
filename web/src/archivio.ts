// Libri dello studente: dove stanno (IndexedDB) e come si aprono (PDF.js).
// I file restano in questo browser: qui non c'è nessuna chiamata al server.
import {
  getDocument,
  GlobalWorkerOptions,
  InvalidPDFException,
  OPS,
  PasswordException,
  PDFDataRangeTransport,
  PermissionFlag,
  Util,
} from 'pdfjs-dist'
import type { PDFDocumentProxy, PDFPageProxy } from 'pdfjs-dist'
import indirizzoWorker from 'pdfjs-dist/build/pdf.worker.min.mjs?url'

// PDF.js lavora in un processo a parte: con ?url Vite pubblica il file e ci dà l'indirizzo giusto
GlobalWorkerOptions.workerSrc = indirizzoWorker

export type Libro = {
  id: string
  titolo: string
  pagine: number
  pagina: number // ultima pagina letta
  peso: number // in byte
  copertina: string // prima pagina in piccolo
  aperto: number // ultima apertura, per l'ordine nella libreria
}

// Posizioni da 0 a 1 rispetto alla pagina: valgono con qualsiasi zoom
export type Rettangolo = { x: number; y: number; larghezza: number; altezza: number }

export type TipoEvidenziazione = 'idea' | 'definizione' | 'domanda' | 'esempio'

export type Evidenziazione = {
  id: string
  id_libro: string
  pagina: number
  tipo: TipoEvidenziazione
  testo: string
  nota: string
  rettangoli: Rettangolo[]
}

// Un pezzo di testo del PDF: da quale a quale lettera del testo, e dove sta sulla pagina
export type Pezzo = Rettangolo & { inizio: number; fine: number; carattere: string }
export type TestoPagina = { testo: string; pezzi: Pezzo[] }

export type PaginaEstratta = { testo: string } | { immagine: string }

const LATO_IMMAGINE = 1400 // lato lungo delle pagine scansionate, in punti
const LATO_COPERTINA = 360
const POCHE_LETTERE = 40 // sotto questa soglia la pagina è quasi vuota o scansionata

// ---------- IndexedDB ----------

function aspetta<T>(richiesta: IDBRequest<T>): Promise<T> {
  return new Promise((riuscito, fallito) => {
    richiesta.onsuccess = () => riuscito(richiesta.result)
    richiesta.onerror = () => fallito(richiesta.error)
  })
}

function concludi(operazione: IDBTransaction): Promise<void> {
  return new Promise((riuscito, fallito) => {
    operazione.oncomplete = () => riuscito()
    operazione.onabort = () => fallito(operazione.error)
  })
}

function apri_archivio(): Promise<IDBDatabase> {
  const richiesta = indexedDB.open('besidely-libri', 1)
  // Gira solo la prima volta. I file stanno a parte: l'elenco si legge senza caricarli
  richiesta.onupgradeneeded = () => {
    const archivio = richiesta.result
    archivio.createObjectStore('libri', { keyPath: 'id' })
    archivio.createObjectStore('file')
    const evidenziazioni = archivio.createObjectStore('evidenziazioni', { keyPath: 'id' })
    evidenziazioni.createIndex('per_libro', 'id_libro')
  }
  return aspetta(richiesta)
}

export async function elenca_libri(): Promise<Libro[]> {
  const archivio = await apri_archivio()
  const libri: Libro[] = await aspetta(archivio.transaction('libri').objectStore('libri').getAll())
  archivio.close()
  libri.sort((a, b) => b.aperto - a.aperto)
  return libri
}

export async function leggi_file(id: string): Promise<Blob> {
  const archivio = await apri_archivio()
  const file: Blob | undefined = await aspetta(archivio.transaction('file').objectStore('file').get(id))
  archivio.close()
  if (file === undefined) {
    throw new Error('This book is no longer in this browser. Add the file again.')
  }
  return file
}

export async function salva_libro(libro: Libro, file?: Blob) {
  const archivio = await apri_archivio()
  const operazione = archivio.transaction(['libri', 'file'], 'readwrite')
  operazione.objectStore('libri').put(libro)
  if (file) {
    operazione.objectStore('file').put(file, libro.id)
  }
  await concludi(operazione)
  archivio.close()
}

export async function elimina_libro(id: string) {
  const evidenziazioni = await elenca_evidenziazioni(id)
  const archivio = await apri_archivio()
  const operazione = archivio.transaction(['libri', 'file', 'evidenziazioni'], 'readwrite')
  operazione.objectStore('libri').delete(id)
  operazione.objectStore('file').delete(id)
  for (const evidenziazione of evidenziazioni) {
    operazione.objectStore('evidenziazioni').delete(evidenziazione.id)
  }
  await concludi(operazione)
  archivio.close()
}

export async function elenca_evidenziazioni(id_libro: string): Promise<Evidenziazione[]> {
  const archivio = await apri_archivio()
  const indice = archivio.transaction('evidenziazioni').objectStore('evidenziazioni').index('per_libro')
  const evidenziazioni: Evidenziazione[] = await aspetta(indice.getAll(id_libro))
  archivio.close()
  return evidenziazioni
}

export async function salva_evidenziazione(evidenziazione: Evidenziazione) {
  const archivio = await apri_archivio()
  const operazione = archivio.transaction('evidenziazioni', 'readwrite')
  operazione.objectStore('evidenziazioni').put(evidenziazione)
  await concludi(operazione)
  archivio.close()
}

export async function elimina_evidenziazione(id: string) {
  const archivio = await apri_archivio()
  const operazione = archivio.transaction('evidenziazioni', 'readwrite')
  operazione.objectStore('evidenziazioni').delete(id)
  await concludi(operazione)
  archivio.close()
}

// ---------- Aprire un PDF ----------

// File che PDF.js chiede solo per certi PDF: caratteri mancanti, scansioni compresse, lingue asiatiche.
// Vite li pubblica con il sito e qui abbiamo l'indirizzo di ognuno.
const FILE_DI_PDFJS = import.meta.glob<string>(
  [
    '/node_modules/pdfjs-dist/wasm/*.wasm',
    '/node_modules/pdfjs-dist/standard_fonts/*.{pfb,ttf}',
    '/node_modules/pdfjs-dist/cmaps/*.bcmap',
  ],
  { query: '?url&no-inline', import: 'default', eager: true },
)

// PDF.js chiama fetch() con il nome del file che gli serve
class FileDiPdfjs {
  async fetch({ filename }: { filename: string }): Promise<Uint8Array> {
    for (const percorso in FILE_DI_PDFJS) {
      if (percorso.endsWith('/' + filename)) {
        const risposta = await fetch(FILE_DI_PDFJS[percorso])
        return new Uint8Array(await risposta.arrayBuffer())
      }
    }
    throw new Error('File di PDF.js non trovato: ' + filename)
  }
}

// Dà a PDF.js solo i pezzi di file che chiede: un libro da 200 MB non finisce tutto in memoria
class FileAPezzi extends PDFDataRangeTransport {
  file: Blob

  constructor(file: Blob) {
    super(file.size, null)
    this.file = file
  }

  async requestDataRange(inizio: number, fine: number) {
    const pezzo = await this.file.slice(inizio, fine).arrayBuffer()
    this.onDataRange(inizio, new Uint8Array(pezzo))
  }
}

const BLOCCATO =
  'This PDF is locked by its publisher or by a password, and we do not unlock files. ' +
  'Look for a version that is free to use, or ask your teacher.'
const ROVINATO = 'This file is damaged or is not really a PDF. Try downloading it again.'

// Chi la usa chiude il documento con documento.loadingTask.destroy().
// Gli errori hanno già il messaggio in inglese da mostrare allo studente.
export async function apri_pdf(file: Blob): Promise<PDFDocumentProxy> {
  if (file.size === 0) {
    throw new Error(ROVINATO)
  }
  const apertura = getDocument({
    range: new FileAPezzi(file),
    disableAutoFetch: true,
    disableStream: true,
    BinaryDataFactory: FileDiPdfjs,
  })
  try {
    const documento = await apertura.promise
    // Alcuni PDF si aprono ma vietano di copiare il testo: li rispettiamo come quelli con password
    const permessi = await documento.getPermissions()
    if (permessi !== null && !permessi.has(PermissionFlag.COPY)) {
      throw new Error(BLOCCATO)
    }
    return documento
  } catch (errore) {
    apertura.destroy()
    if (errore instanceof PasswordException) {
      throw new Error(BLOCCATO, { cause: errore })
    }
    if (errore instanceof InvalidPDFException) {
      throw new Error(ROVINATO, { cause: errore })
    }
    throw errore
  }
}

export async function aggiungi_libro(file: File): Promise<Libro> {
  const documento = await apri_pdf(file)
  try {
    const libro: Libro = {
      id: crypto.randomUUID(),
      titolo: file.name.replace(/\.pdf$/i, ''),
      pagine: documento.numPages,
      pagina: 1,
      peso: file.size,
      copertina: await fotografa_pagina(await documento.getPage(1), LATO_COPERTINA),
      aperto: Date.now(),
    }
    await salva_libro(libro, file)
    return libro
  } finally {
    documento.loadingTask.destroy()
  }
}

// ---------- Leggere una pagina ----------

// Disegna la pagina in JPEG, scritta come "data:image/jpeg;base64,..."
async function fotografa_pagina(pagina: PDFPageProxy, lato: number): Promise<string> {
  const naturale = pagina.getViewport({ scale: 1 })
  const scala = lato / Math.max(naturale.width, naturale.height)
  const vista = pagina.getViewport({ scale: scala })
  const tela = document.createElement('canvas')
  tela.width = Math.round(vista.width)
  tela.height = Math.round(vista.height)
  await pagina.render({ canvas: tela, viewport: vista }).promise
  const immagine = tela.toDataURL('image/jpeg', 0.8)
  tela.width = 0 // libera subito la memoria
  return immagine
}

// Il PDF conosce solo pezzi di riga: qui li uniamo in paragrafi separati da una riga vuota
export async function leggi_testo(documento: PDFDocumentProxy, numero: number): Promise<TestoPagina> {
  const pagina = await documento.getPage(numero)
  const vista = pagina.getViewport({ scale: 1 })
  const contenuto = await pagina.getTextContent()

  let testo = ''
  const pezzi: Pezzo[] = []
  let a_capo = false
  let riga = { x: 0, y: 0, altezza: 0 } // inizio dell'ultima riga letta

  for (const parte of contenuto.items) {
    if (!('str' in parte)) {
      continue // segni di struttura, senza testo
    }
    const posizione = Util.transform(vista.transform, parte.transform)
    const x = posizione[4]
    const y = posizione[5]
    const altezza = Math.hypot(posizione[2], posizione[3])

    if (parte.str.trim() !== '') {
      if (testo === '') {
        riga = { x, y, altezza }
      } else if (a_capo) {
        const distanza = y - riga.y
        const riga_lontana = distanza > altezza * 1.8
        const altro_corpo = Math.abs(altezza - riga.altezza) > altezza * 0.15
        const rientro = x > riga.x + altezza * 0.8 && /[.!?:"”]\s*$/.test(testo)
        const punto_elenco = /^(•|◦|▪|\d+[.)]\s)/.test(parte.str)

        if (riga_lontana || altro_corpo || rientro || punto_elenco) {
          testo = testo.trimEnd() + '\n\n'
        } else if (/[a-z]-$/.test(testo) && /^[a-z]/.test(parte.str)) {
          testo = testo.slice(0, -1) // parola spezzata a fine riga: "photo-" + "synthesis"
        } else if (!testo.endsWith(' ')) {
          testo += ' '
        }
        riga = { x, y, altezza }
      }
      a_capo = false
      pezzi.push({
        inizio: testo.length,
        fine: testo.length + parte.str.length,
        x: x / vista.width,
        y: (y - altezza * 0.9) / vista.height,
        larghezza: parte.width / vista.width,
        altezza: (altezza * 1.15) / vista.height,
        carattere: contenuto.styles[parte.fontName].fontFamily,
      })
      testo += parte.str
    } else if (parte.str !== '' && testo !== '' && !testo.endsWith(' ')) {
      testo += ' '
    }

    if (parte.hasEOL) {
      a_capo = true
    }
  }
  return { testo, pezzi }
}

const metro = document.createElement('canvas').getContext('2d')!

// Dove sta sulla pagina il testo da una lettera a un'altra (per la ricerca e la vista testo).
// Il PDF dà solo la larghezza del pezzo intero: quella delle lettere la stimiamo con un carattere simile.
export function trova_rettangoli(pagina: TestoPagina, inizio: number, fine: number): Rettangolo[] {
  const rettangoli: Rettangolo[] = []
  for (const pezzo of pagina.pezzi) {
    const da = Math.max(inizio, pezzo.inizio)
    const a = Math.min(fine, pezzo.fine)
    if (da >= a) {
      continue
    }
    metro.font = '20px ' + pezzo.carattere
    const intero = metro.measureText(pagina.testo.slice(pezzo.inizio, pezzo.fine)).width
    const prima = metro.measureText(pagina.testo.slice(pezzo.inizio, da)).width
    const dentro = metro.measureText(pagina.testo.slice(da, a)).width
    rettangoli.push({
      x: pezzo.x + (prima / intero) * pezzo.larghezza,
      y: pezzo.y,
      larghezza: (dentro / intero) * pezzo.larghezza,
      altezza: pezzo.altezza,
    })
  }
  return rettangoli
}

// Per la schermata Appunti: il testo della pagina, oppure la sua foto se è una scansione
export async function estrai_pagina(documento: PDFDocumentProxy, numero: number): Promise<PaginaEstratta> {
  const { testo } = await leggi_testo(documento, numero)
  if (testo.length >= POCHE_LETTERE) {
    return { testo }
  }
  // Poco testo: se la pagina disegna qualcosa è una scansione, altrimenti è davvero (quasi) vuota
  const pagina = await documento.getPage(numero)
  const comandi = await pagina.getOperatorList()
  const disegni = [
    OPS.paintImageXObject,
    OPS.paintInlineImageXObject,
    OPS.paintImageMaskXObject,
    OPS.constructPath,
  ]
  for (const comando of comandi.fnArray) {
    if (disegni.includes(comando)) {
      return { immagine: await fotografa_pagina(pagina, LATO_IMMAGINE) }
    }
  }
  return { testo }
}

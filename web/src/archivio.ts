// I PDF dello studente: dove stanno (IndexedDB) e come si aprono (PDF.js).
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
import type { RispostaDocumento } from './api.ts'
import { CORTA, misuraACapo, separaColonne } from './colonne.ts'
import type { Parte } from './colonne.ts'
import { messaggioDi } from './testi.ts'

// PDF.js lavora in un processo a parte: con ?url Vite pubblica il file e ci dà l'indirizzo giusto
GlobalWorkerOptions.workerSrc = indirizzoWorker

export type Libro = {
  id: string
  di: string // l'account che l'ha messo: su un computer condiviso ognuno vede solo i suoi
  aula: string | null // dove l'ha messo, null = la sua da solo
  titolo: string
  pagine: number
  pagina: number // ultima pagina letta
  peso: number // in byte
  copertina: string // prima pagina in piccolo
  aperto: number // ultima apertura, per l'ordine sul ripiano
  copiaVietata?: boolean // lo ha deciso l'editore: si legge, ma il testo non va all'AI
  documento?: string // id del suo testo sul server: c'è se l'AI lo può leggere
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
const MASSIMO_LETTERE = 20_000 // quante ne accetta il server per una pagina

/** Un guaio con un PDF. Il messaggio è già la frase in inglese da mostrare. */
export class ErroreLibro extends Error {}

/** Come messaggioDi, ma conosce anche i guai dei PDF e dell'archivio. */
export function messaggioLibro(errore: unknown): string {
  if (errore instanceof ErroreLibro) {
    return errore.message
  }
  if (errore instanceof DOMException && errore.name === 'QuotaExceededError') {
    return 'There is not enough space left in this browser. Remove a PDF and try again.'
  }
  return messaggioDi(errore)
}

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

function apriArchivio(): Promise<IDBDatabase> {
  const richiesta = indexedDB.open('besidely-libri', 2)
  // Gira solo quando manca qualcosa. I file stanno a parte: l'elenco si legge senza caricarli
  richiesta.onupgradeneeded = (evento) => {
    const archivio = richiesta.result
    if (evento.oldVersion < 1) {
      archivio.createObjectStore('libri', { keyPath: 'id' })
      archivio.createObjectStore('file')
      const evidenziazioni = archivio.createObjectStore('evidenziazioni', { keyPath: 'id' })
      evidenziazioni.createIndex('per_libro', 'id_libro')
    }
    archivio.createObjectStore('conversazioni')
  }
  return aspetta(richiesta)
}

export async function elencaLibri(idUtente: string): Promise<Libro[]> {
  const archivio = await apriArchivio()
  const tutti: Libro[] = await aspetta(archivio.transaction('libri').objectStore('libri').getAll())
  archivio.close()
  const libri = tutti.filter((libro) => libro.di === idUtente)
  libri.sort((a, b) => b.aperto - a.aperto)
  return libri
}

export async function leggiFile(id: string): Promise<Blob> {
  const archivio = await apriArchivio()
  const file: Blob | ArrayBuffer | undefined = await aspetta(
    archivio.transaction('file').objectStore('file').get(id),
  )
  archivio.close()
  if (file === undefined) {
    throw new ErroreLibro('This PDF is no longer in this browser. Add the file again.')
  }
  return new Blob([file], { type: 'application/pdf' })
}

// In una finestra privata Safari tiene i byte ma non i file, e dopo averne rifiutato uno il suo archivio resta
// bloccato: si prova prima con un file finto, in un archivio a parte
async function tieneIFile(): Promise<boolean> {
  const nome = 'besidely-prova-' + Date.now()
  const richiesta = indexedDB.open(nome)
  richiesta.onupgradeneeded = () => richiesta.result.createObjectStore('file')
  const archivio = await aspetta(richiesta)
  try {
    await aspetta(
      archivio
        .transaction('file', 'readwrite')
        .objectStore('file')
        .put(new Blob(['prova']), 1),
    )
    return true
  } catch {
    return false
  } finally {
    archivio.close()
    indexedDB.deleteDatabase(nome)
  }
}

export async function salvaLibro(libro: Libro, file?: Blob | ArrayBuffer) {
  const archivio = await apriArchivio()
  const operazione = archivio.transaction(['libri', 'file'], 'readwrite')
  operazione.objectStore('libri').put(libro)
  if (file) {
    operazione.objectStore('file').put(file, libro.id)
  }
  await concludi(operazione)
  archivio.close()
}

export async function eliminaLibro(id: string) {
  const evidenziazioni = await elencaEvidenziazioni(id)
  const archivio = await apriArchivio()
  const operazione = archivio.transaction(['libri', 'file', 'evidenziazioni'], 'readwrite')
  operazione.objectStore('libri').delete(id)
  operazione.objectStore('file').delete(id)
  for (const evidenziazione of evidenziazioni) {
    operazione.objectStore('evidenziazioni').delete(evidenziazione.id)
  }
  await concludi(operazione)
  archivio.close()
}

/** Quando si cancella l'account: di quella persona in questo browser non resta niente. */
export async function eliminaTutto(idUtente: string) {
  for (const libro of await elencaLibri(idUtente)) {
    await eliminaLibro(libro.id)
    if (libro.documento !== undefined) {
      await eliminaConversazione(idUtente + libro.documento)
    }
  }
}

export async function elencaEvidenziazioni(id_libro: string): Promise<Evidenziazione[]> {
  const archivio = await apriArchivio()
  const indice = archivio.transaction('evidenziazioni').objectStore('evidenziazioni').index('per_libro')
  const evidenziazioni: Evidenziazione[] = await aspetta(indice.getAll(id_libro))
  archivio.close()
  return evidenziazioni
}

export async function salvaEvidenziazione(evidenziazione: Evidenziazione) {
  const archivio = await apriArchivio()
  const operazione = archivio.transaction('evidenziazioni', 'readwrite')
  operazione.objectStore('evidenziazioni').put(evidenziazione)
  await concludi(operazione)
  archivio.close()
}

export async function eliminaEvidenziazione(id: string) {
  const archivio = await apriArchivio()
  const operazione = archivio.transaction('evidenziazioni', 'readwrite')
  operazione.objectStore('evidenziazioni').delete(id)
  await concludi(operazione)
  archivio.close()
}

// Le domande fatte all'AI su un documento. Il server non le ridà, e sono poche a settimana: non si devono perdere

export type Conversazione = { domanda: string; risposta: RispostaDocumento }[]

/** `chiave` tiene insieme la persona e il documento: lo stesso browser può servire a due compagni. */
export async function leggiConversazione(chiave: string): Promise<Conversazione> {
  const archivio = await apriArchivio()
  const negozio = archivio.transaction('conversazioni').objectStore('conversazioni')
  const conversazione: Conversazione | undefined = await aspetta(negozio.get(chiave))
  archivio.close()
  return conversazione ?? []
}

export async function salvaConversazione(chiave: string, conversazione: Conversazione) {
  const archivio = await apriArchivio()
  const operazione = archivio.transaction('conversazioni', 'readwrite')
  operazione.objectStore('conversazioni').put(conversazione, chiave)
  await concludi(operazione)
  archivio.close()
}

export async function eliminaConversazione(chiave: string) {
  const archivio = await apriArchivio()
  const operazione = archivio.transaction('conversazioni', 'readwrite')
  operazione.objectStore('conversazioni').delete(chiave)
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
  'This PDF is locked with a password, and we do not unlock files. ' +
  'Look for a version that is free to use, or ask your teacher.'
const ROVINATO = 'This file is damaged or is not really a PDF. Try downloading it again.'

// Chi la usa chiude il documento con documento.loadingTask.destroy().
export async function apriPdf(file: Blob): Promise<PDFDocumentProxy> {
  if (file.size === 0) {
    throw new ErroreLibro(ROVINATO)
  }
  try {
    await file.slice(0, 1).arrayBuffer()
  } catch (errore) {
    // scelto e poi spostato o cancellato: PDF.js resterebbe ad aspettare per sempre
    throw new ErroreLibro("We can't read this file. It may have been moved: pick it again.", {
      cause: errore,
    })
  }
  const apertura = getDocument({
    range: new FileAPezzi(file),
    disableAutoFetch: true,
    disableStream: true,
    BinaryDataFactory: FileDiPdfjs,
  })
  try {
    return await apertura.promise
  } catch (errore) {
    apertura.destroy()
    if (errore instanceof PasswordException) {
      throw new ErroreLibro(BLOCCATO, { cause: errore })
    }
    if (errore instanceof InvalidPDFException) {
      throw new ErroreLibro(ROVINATO, { cause: errore })
    }
    throw errore
  }
}

/** Alcuni PDF si aprono ma vietano di copiare il testo. */
export async function vietaCopia(documento: PDFDocumentProxy): Promise<boolean> {
  const permessi = await documento.getPermissions()
  return permessi !== null && !permessi.has(PermissionFlag.COPY)
}

export interface NuovoLibro {
  di: string
  aula: string | null
  titolo: string
  documento?: string // c'è se il suo testo è già sul server
}

/** Mette un PDF nell'archivio. */
export async function aggiungiLibro(
  file: Blob,
  documento: PDFDocumentProxy,
  nuovo: NuovoLibro,
): Promise<Libro> {
  const libro: Libro = {
    ...nuovo,
    id: crypto.randomUUID(),
    pagine: documento.numPages,
    pagina: 1,
    peso: file.size,
    copertina: await fotografaPagina(await documento.getPage(1), LATO_COPERTINA),
    aperto: Date.now(),
    copiaVietata: await vietaCopia(documento),
  }
  // senza, il browser può cancellare i libri quando lo spazio è poco
  navigator.storage?.persist?.()
  const daTenere = (await tieneIFile()) ? file : await file.arrayBuffer()
  await salvaLibro(libro, daTenere)
  return libro
}

/** Un PDF nuovo con solo queste pagine: così i numeri nel browser e sul server sono gli stessi. */
export async function ritaglia(documento: PDFDocumentProxy, da: number, a: number): Promise<Blob> {
  const pagine: [number, number] = [da - 1, a - 1] // per PDF.js la prima è la numero 0
  const dati = await documento.extractPages([{ document: null, includePages: [pagine] }])
  return new Blob([dati as Uint8Array<ArrayBuffer>], { type: 'application/pdf' })
}

// ---------- Leggere una pagina ----------

/** La pagina su una tela nuova, col lato lungo di `lato` punti. */
export async function disegnaPagina(pagina: PDFPageProxy, lato: number): Promise<HTMLCanvasElement> {
  const naturale = pagina.getViewport({ scale: 1 })
  const scala = lato / Math.max(naturale.width, naturale.height)
  const vista = pagina.getViewport({ scale: scala })
  const tela = document.createElement('canvas')
  tela.width = Math.round(vista.width)
  tela.height = Math.round(vista.height)
  await pagina.render({ canvas: tela, viewport: vista }).promise
  return tela
}

// La stessa in JPEG, scritta come "data:image/jpeg;base64,..."
async function fotografaPagina(pagina: PDFPageProxy, lato: number): Promise<string> {
  const tela = await disegnaPagina(pagina, lato)
  const immagine = tela.toDataURL('image/jpeg', 0.8)
  tela.width = 0 // libera subito la memoria
  return immagine
}

// Il PDF conosce solo pezzi di riga: qui li uniamo in paragrafi separati da una riga vuota
export async function leggiTesto(documento: PDFDocumentProxy, numero: number): Promise<TestoPagina> {
  const pagina = await documento.getPage(numero)
  const vista = pagina.getViewport({ scale: 1 })
  const contenuto = await pagina.getTextContent()

  const parti: Parte[] = []
  for (const parte of contenuto.items) {
    if (!('str' in parte)) {
      continue // segni di struttura, senza testo
    }
    const posizione = Util.transform(vista.transform, parte.transform)
    parti.push({
      str: parte.str,
      x: posizione[4],
      y: posizione[5],
      larghezza: parte.width,
      altezza: Math.hypot(posizione[2], posizione[3]),
      carattere: contenuto.styles[parte.fontName].fontFamily,
      hasEOL: parte.hasEOL,
    })
  }

  const ordinate = separaColonne(parti)
  let testo = ''
  const pezzi: Pezzo[] = []
  let aCapo = false
  let riga = { x: 0, y: 0, altezza: 0 } // inizio dell'ultima riga letta
  let fineRiga = 0 // e dove finisce

  for (const parte of ordinate) {
    const { x, y, altezza } = parte
    if (parte.str.trim() !== '') {
      if (testo === '') {
        riga = { x, y, altezza }
      } else if (aCapo) {
        const distanza = y - riga.y
        let rigaLontana = distanza > altezza * 1.8
        if (rigaLontana) {
          // con l'interlinea doppia sono lontane tutte: conta se è più del solito, o se la riga sopra finiva prima
          const solito = misuraACapo(ordinate, altezza)
          const corta = fineRiga - riga.x < solito.larghezza * CORTA && !/^\p{Ll}/u.test(parte.str)
          rigaLontana = distanza > solito.distanza * 1.15 || corta
        }
        const altroCorpo = Math.abs(altezza - riga.altezza) > altezza * 0.15
        const rientro = x > riga.x + altezza * 0.8 && /[.!?:"”]\s*$/.test(testo)
        const puntoElenco = /^(•|◦|▪|\d+[.)]\s)/.test(parte.str)

        if (rigaLontana || altroCorpo || rientro || puntoElenco) {
          testo = testo.trimEnd() + '\n\n'
        } else if (/[a-z]-$/.test(testo) && /^[a-z]/.test(parte.str)) {
          testo = testo.slice(0, -1) // parola spezzata a fine riga: "photo-" + "synthesis"
        } else if (!testo.endsWith(' ')) {
          testo += ' '
        }
        riga = { x, y, altezza }
      }
      aCapo = false
      fineRiga = x + parte.larghezza
      pezzi.push({
        inizio: testo.length,
        fine: testo.length + parte.str.length,
        x: x / vista.width,
        y: (y - altezza * 0.9) / vista.height,
        larghezza: parte.larghezza / vista.width,
        altezza: (altezza * 1.15) / vista.height,
        carattere: parte.carattere,
      })
      testo += parte.str
    } else if (parte.str !== '' && testo !== '' && !testo.endsWith(' ')) {
      testo += ' '
    }

    if (parte.hasEOL) {
      aCapo = true
    }
  }
  return { testo, pezzi }
}

const metro = document.createElement('canvas').getContext('2d')!

// Dove sta sulla pagina il testo da una lettera a un'altra (per la ricerca e la vista testo).
// Il PDF dà solo la larghezza del pezzo intero: quella delle lettere la stimiamo con un carattere simile.
export function trovaRettangoli(pagina: TestoPagina, inizio: number, fine: number): Rettangolo[] {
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

/** Il testo ridotto a lettere e numeri attaccati, e per ognuno il posto che aveva. */
function soloLettere(testo: string): { lettere: string; posti: number[] } {
  let lettere = ''
  const posti: number[] = []
  for (let posto = 0; posto < testo.length; posto++) {
    // NFKC scioglie i segni doppi dei PDF: "ﬁ" è un carattere solo e diventa "fi"
    for (const lettera of testo[posto].normalize('NFKC').toLowerCase()) {
      if (/[\p{L}\p{N}]/u.test(lettera)) {
        lettere += lettera
        posti.push(posto)
      }
    }
  }
  return { lettere, posti }
}

/** Dove sta nella pagina una frase citata dall'AI, senza badare a spazi, virgole e maiuscole. */
export function trovaFrase(testo: string, frase: string): { inizio: number; fine: number } | null {
  const cercata = soloLettere(frase).lettere
  const { lettere, posti } = soloLettere(testo)
  const primo = lettere.indexOf(cercata)
  if (cercata === '' || primo === -1) {
    return null
  }
  return { inizio: posti[primo], fine: posti[primo + cercata.length - 1] + 1 }
}

/** Una pagina con poche lettere che disegna qualcosa è una scansione. Senza disegni è solo (quasi) vuota. */
export async function eScansione(documento: PDFDocumentProxy, numero: number): Promise<boolean> {
  const { testo } = await leggiTesto(documento, numero)
  if (testo.length >= POCHE_LETTERE) {
    return false
  }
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
      return true
    }
  }
  return false
}

/** Quello che va al server: il testo della pagina, oppure la sua foto se è una scansione. */
export async function estraiPagina(documento: PDFDocumentProxy, numero: number): Promise<PaginaEstratta> {
  if (await eScansione(documento, numero)) {
    return { immagine: await fotografaPagina(await documento.getPage(numero), LATO_IMMAGINE) }
  }
  const { testo } = await leggiTesto(documento, numero)
  return { testo: testo.slice(0, MASSIMO_LETTERE) }
}

/**
 * Da quale pagina di un PDF comincia un documento che è già sul server, oppure null se è un altro PDF.
 * Serve su un altro dispositivo, dove il documento può essere un capitolo e il file il libro intero.
 */
export async function trovaInizio(documento: PDFDocumentProxy, pagineSalvate: string[]) {
  for (let posto = 0; posto < pagineSalvate.length; posto++) {
    const cercata = soloLettere(pagineSalvate[posto]).lettere
    if (cercata.length < POCHE_LETTERE) {
      continue // vuota: somiglia a tutte
    }
    for (let numero = posto + 1; numero <= documento.numPages; numero++) {
      const { testo } = await leggiTesto(documento, numero)
      if (soloLettere(testo).lettere === cercata) {
        return numero - posto
      }
    }
  }
  return null
}

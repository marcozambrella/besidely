// Il PDF di chi prova l'AI senza account: si apre qui nel browser e si tiene solo il testo.
// Sta in un file a parte perché si porta dietro PDF.js: ProvaTua.tsx lo scarica quando uno sceglie un PDF.
import type { PDFDocumentProxy } from 'pdfjs-dist'
import { ErroreServer } from './api.ts'
import { apriPdf, ErroreLibro, eScansione, leggiTesto, messaggioLibro, vietaCopia } from './archivio.ts'

const COPIA_VIETATA =
  "The publisher of this PDF doesn't allow copying its text, so the AI can't read it. Try another one."

export interface TestoPdf {
  pagine: string[]
  figure: number // quante pagine sono solo un'immagine: il loro testo è vuoto
}

/** Apre il file, lo usa e lo richiude. Gli errori escono con la frase già pronta da mostrare. */
async function conIlPdf<Esito>(
  file: File,
  usa: (documento: PDFDocumentProxy) => Promise<Esito>,
): Promise<Esito> {
  try {
    const documento = await apriPdf(file)
    try {
      return await usa(documento)
    } finally {
      documento.loadingTask.destroy()
    }
  } catch (guasto) {
    throw new ErroreServer('pdf', messaggioLibro(guasto))
  }
}

export function contaPagine(file: File): Promise<number> {
  return conIlPdf(file, async (documento) => {
    if (await vietaCopia(documento)) {
      throw new ErroreLibro(COPIA_VIETATA)
    }
    return documento.numPages
  })
}

export function leggiPagine(file: File, da: number, a: number): Promise<TestoPdf> {
  return conIlPdf(file, async (documento) => {
    const pagine: string[] = []
    let figure = 0
    for (let numero = da; numero <= a; numero++) {
      if (await eScansione(documento, numero)) {
        figure += 1
        pagine.push('') // il posto resta: il server conta le pagine
      } else {
        const { testo } = await leggiTesto(documento, numero)
        pagine.push(testo)
      }
    }
    return { pagine, figure }
  })
}

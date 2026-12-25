// Il controllo di Cloudflare che dall'altra parte c'è una persona (si chiama Turnstile). Serve solo a chi prova l'AI
// senza account. Di solito non si vede; se ha un dubbio mostra una casella da spuntare.
import { ErroreServer } from './api.ts'

const PROGRAMMA = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit'
// È pubblica: quella segreta ce l'ha solo il server. Quella corta è di Cloudflare per le prove e dice sempre di sì:
// la nostra funziona solo sul sito vero
const CHIAVE = import.meta.env.DEV ? '1x00000000000000000000AA' : '0x4AAAAAAG-8jFI7ShwUNkSP'
const ATTESA = 60_000 // millisecondi: c'è anche il tempo di spuntare la casella

const BLOCCATO =
  "The check that you're human didn't load. An ad blocker or a school network may be stopping it. " +
  'Turn the blocker off for this page, or try from another network.'
const NON_RIUSCITO = "We couldn't check that you're human. Please try again."

interface Turnstile {
  render: (dove: HTMLElement, opzioni: object) => string // risponde con il nome del riquadro
  remove: (riquadro: string) => void
}

declare global {
  interface Window {
    turnstile?: Turnstile
  }
}

let caricato: Promise<void> | null = null

/** Si chiama quando la persona apre la prova, mai prima: chi guarda la pagina e basta non passa da Cloudflare. */
export function caricaControllo(): Promise<void> {
  if (caricato !== null) {
    return caricato
  }
  caricato = new Promise((riuscito, fallito) => {
    const programma = document.createElement('script')
    function bloccato() {
      programma.remove()
      caricato = null // il prossimo tentativo lo scarica di nuovo
      fallito(new ErroreServer('robot', BLOCCATO))
    }
    programma.src = PROGRAMMA
    programma.onerror = bloccato
    programma.onload = () => {
      // certi blocchi pubblicità lo sostituiscono con un file vuoto
      if (window.turnstile === undefined) {
        bloccato()
      } else {
        riuscito()
      }
    }
    document.head.append(programma)
  })
  return caricato
}

/** Un gettone nuovo a ogni tentativo: ognuno vale una volta sola. `dove` è vuoto finché non serve la casella. */
export async function chiediGettone(dove: HTMLElement): Promise<string> {
  await caricaControllo()
  const turnstile = window.turnstile!
  let riquadro = ''
  let sveglia = 0
  try {
    return await new Promise((riuscito, fallito) => {
      function nonRiuscito() {
        fallito(new ErroreServer('robot', NON_RIUSCITO))
        return true // dice a Turnstile che all'errore ci pensiamo noi
      }
      sveglia = window.setTimeout(nonRiuscito, ATTESA)
      riquadro = turnstile.render(dove, {
        sitekey: CHIAVE,
        appearance: 'interaction-only',
        size: dove.clientWidth < 300 ? 'compact' : 'flexible',
        theme: 'light',
        language: 'en',
        retry: 'never',
        callback: riuscito,
        'error-callback': nonRiuscito,
        'timeout-callback': nonRiuscito,
        'unsupported-callback': nonRiuscito,
      })
    })
  } finally {
    clearTimeout(sveglia)
    turnstile.remove(riquadro)
  }
}

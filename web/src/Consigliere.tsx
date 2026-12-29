// Il cerchietto in basso a destra: si tocca e si apre la chat che aiuta a scegliere la modalità e a capire come
// studiare. Sta nella pagina delle stanze e dove si sceglie la modalità; accanto ai documenti c'è AiutoAI.tsx.
import { useEffect, useRef, useState } from 'react'
import { chiediAlConsigliere } from './api.ts'
import type { Modalita, RispostaConsigliere, Scambio } from './api.ts'
import { AreaLettura } from './Lettura.tsx'
import { NOMI_MODALITA } from './modalita.ts'
import { AIaRiposo, Numeri988, ScriviDomanda } from './PezziAI.tsx'
import { Icona } from './Pezzi.tsx'
import { usePiccolo } from './schermo.ts'
import { useStatoAI } from './statoAI.ts'
import { messaggioDi } from './testi.ts'
import './Materiali.css' // i fumetti di domanda e risposta sono gli stessi
import './Consigliere.css'

const AL_GIORNO = 5 // domande per persona, come in limiti.py
const RICORDATE = 3 // quante domande di prima capisce il server
const RISPOSTA_MASSIMA = 2000 // quante lettere ne accetta

const PER_COMINCIARE = [
  'I have a test in three days. Where do I start?',
  'I keep picking up my phone while I study',
  'Which mode is best to study with a friend?',
]

const VISTO = 'besidely_consigliere_visto'
const PER_LEGGERLA = 6000 // millisecondi prima che la scritta lasci posto, sul telefono

/** La prima volta su questo browser. Se il browser vieta di ricordarlo è sempre la prima. */
function primaVolta(): boolean {
  try {
    return localStorage.getItem(VISTO) === null
  } catch {
    return true
  }
}

function segnaVisto() {
  try {
    localStorage.setItem(VISTO, '1')
  } catch {
    // vietato dal browser: la scritta tornerà la prossima volta
  }
}

interface Detto {
  domanda: string
  risposta: RispostaConsigliere
}

/** `scegli` riceve la modalità consigliata, quando la persona preme il pulsante. Manca dove non si può ancora scegliere. */
export function Consigliere({ scegli }: { scegli?: (modalita: Modalita) => void }) {
  const [aperto, setAperto] = useState(false)
  const [nuovo, setNuovo] = useState(primaVolta)
  const stato = useStatoAI(true)
  const accesa = stato !== null && stato.accesa
  const cerchietto = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    if (!accesa) {
      return // la scritta non è ancora comparsa
    }
    const letta = setTimeout(() => {
      segnaVisto()
      setNuovo(false)
    }, PER_LEGGERLA)
    return () => clearTimeout(letta)
  }, [accesa])

  function chiudi() {
    setAperto(false)
    // il cerchietto torna in pagina subito dopo: chi usa la tastiera riparte da lì
    setTimeout(() => cerchietto.current?.focus(), 0)
  }

  function accetta(modalita: Modalita) {
    chiudi()
    scegli!(modalita)
  }

  // con l'AI spenta non si invita a chiederle una mano
  if (!accesa) {
    return null
  }
  return (
    <>
      {!aperto && (
        <button
          className={nuovo ? 'cerchietto nuovo' : 'cerchietto'}
          ref={cerchietto}
          onClick={() => setAperto(true)}
        >
          <span>Ask the AI for a hand</span>
          <Faccina />
        </button>
      )}
      <Chat aperto={aperto} chiudi={chiudi} scegli={scegli === undefined ? undefined : accetta} />
    </>
  )
}

/** Un fumetto con gli occhi: è l'AI che parla, non una persona. */
function Faccina() {
  return (
    <svg viewBox="0 0 48 48" aria-hidden="true">
      <path d="M24 7c10 0 17 6 17 14.5s-7 14.5-17 14.5c-1.5 0-3-.1-4.4-.4L11 41l1.5-8.3C9 30 7 26 7 21.5 7 13 14 7 24 7Z" />
      <circle cx="18" cy="20" r="2.3" />
      <circle cx="30" cy="20" r="2.3" />
      <path className="sorriso" d="M18.5 26c3 3.2 8 3.2 11 0" />
    </svg>
  )
}

interface ProprietaChat {
  aperto: boolean // da chiusa resta in pagina, nascosta: riaprendola la conversazione c'è ancora
  chiudi: () => void
  scegli?: (modalita: Modalita) => void
}

function Chat({ aperto, chiudi, scegli }: ProprietaChat) {
  const stato = useStatoAI(aperto)
  const piccolo = usePiccolo()
  // Vive finché la pagina è aperta e non si salva: può parlare di come si sta, e il computer può essere di tutti
  const [conversazione, setConversazione] = useState<Detto[]>([])
  const [domanda, setDomanda] = useState('')
  const [attesa, setAttesa] = useState('') // la domanda che aspetta la risposta
  const [errore, setErrore] = useState('')
  const elenco = useRef<HTMLDivElement>(null)
  const campo = useRef<HTMLTextAreaElement>(null)
  const chiudere = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    if (!aperto) {
      return
    }
    if (piccolo) {
      chiudere.current!.focus() // sul telefono il campo aprirebbe la tastiera sopra a tutto
    } else {
      campo.current!.focus()
    }
  }, [aperto, piccolo])

  // si legge dall'inizio dell'ultima cosa detta: le risposte possono essere più lunghe della finestra
  useEffect(() => {
    const detti = elenco.current!.querySelectorAll('.scambio')
    if (detti.length > 0) {
      const ultimo = detti[detti.length - 1].getBoundingClientRect()
      elenco.current!.scrollTop += ultimo.top - elenco.current!.getBoundingClientRect().top - 8
    }
  }, [conversazione, attesa])

  async function chiedi(chiesta: string) {
    const precedenti: Scambio[] = []
    for (const uno of conversazione.slice(-RICORDATE)) {
      precedenti.push({ domanda: uno.domanda, risposta: uno.risposta.risposta.slice(0, RISPOSTA_MASSIMA) })
    }
    setAttesa(chiesta)
    setDomanda('')
    setErrore('')
    try {
      const risposta = await chiediAlConsigliere(chiesta, precedenti)
      setConversazione([...conversazione, { domanda: chiesta, risposta }])
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
      setDomanda(chiesta) // la domanda torna nel campo: non si riscrive
    }
    setAttesa('')
  }

  const spenta = stato !== null && !stato.accesa
  return (
    <section
      className="cartellino chat-consigliere"
      aria-label="Study helper"
      hidden={!aperto}
      onKeyDown={(evento) => {
        if (evento.key === 'Escape') {
          evento.preventDefault() // chiude solo la chat, non torna alla home
          chiudi()
        }
      }}
    >
      <header>
        <h2>Need a hand?</h2>
        <button className="chiudi" ref={chiudere} aria-label="Close" onClick={chiudi}>
          <Icona disegno="M6 6l12 12M18 6L6 18" />
        </button>
      </header>
      <AIaRiposo stato={stato} intanto="Every mode says what it's for, and Standard always works." />

      <div className="detti" ref={elenco}>
        {conversazione.length === 0 && attesa === '' && (
          <>
            <p>
              Tell me what you have to study and how you feel about it. I'll help you pick a mode and a plan.
            </p>
            <ul className="per-cominciare">
              {PER_COMINCIARE.map((frase) => (
                <li key={frase}>
                  <button className="bottone chiaro piccolo" disabled={spenta} onClick={() => chiedi(frase)}>
                    {frase}
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
        {conversazione.length > 0 && (
          <AreaLettura titolo="Questions and answers" senzaOpzioni>
            {conversazione.map((uno, posto) => (
              <Consiglio key={posto} detto={uno} scegli={scegli} />
            ))}
          </AreaLettura>
        )}
        {attesa !== '' && (
          <div className="scambio">
            <p className="domanda">{attesa}</p>
            <p role="status">Thinking… It takes a few seconds, sometimes a minute.</p>
          </div>
        )}
      </div>
      {errore !== '' && (
        <p className="errore" role="alert">
          {errore}
        </p>
      )}
      <ScriviDomanda
        testo={domanda}
        cambia={setDomanda}
        manda={() => chiedi(domanda.trim())}
        ferma={attesa !== ''}
        esempio="I have a history test on Friday…"
        campo={campo}
      >
        {AL_GIORNO} questions a day: this demo runs on free AI, so limits are tight.
      </ScriviDomanda>
      {/* sempre in vista, anche con l'AI spenta */}
      <InCrisi />
    </section>
  )
}

export function InCrisi() {
  return (
    <p className="crisi">
      In crisis? <a href="tel:988">Call</a> or <a href="sms:988">text 988</a>
    </p>
  )
}

export function Consiglio({ detto, scegli }: { detto: Detto; scegli?: (modalita: Modalita) => void }) {
  const { risposta, fonti, modalita, pericolo } = detto.risposta
  return (
    <div className="scambio">
      <p className="domanda">{detto.domanda}</p>
      <div className={pericolo ? 'risposta importante' : 'risposta'}>
        {/* prima del testo: si vedono subito, senza scorrere */}
        {pericolo && <Numeri988 />}
        <p className="a-capo">{risposta}</p>
        {modalita !== null && scegli !== undefined && (
          <button className="bottone sole" onClick={() => scegli(modalita)}>
            Pick {NOMI_MODALITA[modalita]}
          </button>
        )}
        {fonti.length > 0 && (
          <details>
            <summary>Where this comes from</summary>
            <ul>
              {fonti.map((fonte) => (
                <li key={fonte.indirizzo}>
                  <a href={fonte.indirizzo} target="_blank" rel="noreferrer">
                    {fonte.titolo}
                  </a>
                  , {fonte.autori}, {fonte.anno}
                </li>
              ))}
            </ul>
          </details>
        )}
      </div>
    </div>
  )
}

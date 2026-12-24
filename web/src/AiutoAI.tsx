// L'AI accanto a un documento: le domande, con la pagina da cui viene ogni risposta.
// Quando l'AI è spenta o ha finito la quota tutto il resto funziona lo stesso: qui si dice e basta.
import { useEffect, useRef, useState } from 'react'
import { chiediAlDocumento, leggiStatoAI } from './api.ts'
import type { Scambio } from './api.ts'
import { leggiConversazione, messaggioLibro, salvaConversazione } from './archivio.ts'
import type { Conversazione } from './archivio.ts'
import { useUtente } from './contesto.ts'
import { LIMITI } from './documenti.ts'
import { AreaLettura } from './Lettura.tsx'
import { Risposta } from './Materiali.tsx'
import type { Apri } from './Materiali.tsx'
import './AiutoAI.css'

interface StatoAI {
  accesa: boolean
  quota_finita: boolean
}

/** Come sta l'AI adesso. Si richiede ogni volta che il pannello si apre: può cambiare dopo pochi minuti. */
function useStatoAI(aperto: boolean): StatoAI | null {
  const [stato, setStato] = useState<StatoAI | null>(null)
  useEffect(() => {
    if (aperto) {
      leggiStatoAI().then(setStato, () => setStato(null)) // se il server non risponde lo dirà la domanda
    }
  }, [aperto])
  return stato
}

export function AiutoAI(props: { idDocumento: string; aperto: boolean; apri: Apri }) {
  const stato = useStatoAI(props.aperto)
  return (
    <>
      <h2>Ask the AI</h2>
      {stato !== null && !stato.accesa && (
        <p className="riposo">
          The AI is switched off right now. Your PDF, your highlights and the answers you already have still
          work.
        </p>
      )}
      {stato !== null && stato.accesa && stato.quota_finita && (
        <p className="riposo">
          The AI may be out of free requests. You can try: if it says no, you don't lose anything.
        </p>
      )}
      <Domande idDocumento={props.idDocumento} spenta={stato !== null && !stato.accesa} apri={props.apri} />
    </>
  )
}

/** Al posto dell'AI, per un PDF che si legge e basta. */
export function SenzaAI({ vietata, accendi }: { vietata: boolean; accendi: () => void }) {
  return (
    <>
      <h2>Ask the AI</h2>
      {vietata && (
        <p>
          The publisher of this PDF doesn't allow copying its text, so the AI stays off for it. Reading,
          highlights and reading aloud all work.
        </p>
      )}
      {!vietata && (
        <>
          <p>The AI hasn't read this PDF: it's only in this browser.</p>
          <button className="bottone" onClick={accendi}>
            Let the AI read it
          </button>
        </>
      )}
    </>
  )
}

// ---------- Le domande ----------

const RICORDATE = 3 // quante domande di prima capisce il server
const RISPOSTA_MASSIMA = 2000 // quante lettere ne accetta

function Domande({ idDocumento, spenta, apri }: { idDocumento: string; spenta: boolean; apri: Apri }) {
  const { utente } = useUtente()
  const chiave = utente.id + idDocumento
  const [conversazione, setConversazione] = useState<Conversazione>([])
  const [vecchie, setVecchie] = useState(0) // quante c'erano già aprendo la pagina
  const [domanda, setDomanda] = useState('')
  const [attesa, setAttesa] = useState('') // la domanda che aspetta la risposta
  const [errore, setErrore] = useState('')
  const fondo = useRef<HTMLDivElement>(null)

  useEffect(() => {
    async function carica() {
      const salvata = await leggiConversazione(chiave)
      setConversazione(salvata)
      setVecchie(salvata.length)
    }
    carica().catch(() => {}) // archivio vietato: si parte da zero
  }, [chiave])

  // l'ultima cosa detta resta in vista
  useEffect(() => {
    fondo.current!.scrollIntoView({ block: 'nearest' })
  }, [conversazione, attesa, errore])

  async function chiedi() {
    const chiesta = domanda.trim()
    // Solo quelle di questa visita: "e perché?" si riferisce a loro. Con quelle vecchie il server non potrebbe
    // ridare una risposta già pronta, che non consuma il limite
    const precedenti: Scambio[] = []
    for (const uno of conversazione.slice(vecchie).slice(-RICORDATE)) {
      if (uno.risposta.trovata) {
        precedenti.push({ domanda: uno.domanda, risposta: uno.risposta.risposta.slice(0, RISPOSTA_MASSIMA) })
      }
    }
    setAttesa(chiesta)
    setDomanda('')
    setErrore('')
    try {
      const risposta = await chiediAlDocumento(idDocumento, chiesta, precedenti)
      const nuova = [...conversazione, { domanda: chiesta, risposta }]
      setConversazione(nuova)
      await salvaConversazione(chiave, nuova).catch(() => {}) // vale finché la pagina è aperta
    } catch (guasto) {
      setErrore(messaggioLibro(guasto))
      setDomanda(chiesta) // la domanda torna nel campo: non si riscrive
    }
    setAttesa('')
  }

  return (
    <div className="domande">
      <div className="scambi">
        {conversazione.length === 0 && attesa === '' && (
          <p>
            Ask about these pages in your own words. Every answer shows the sentence and the page it comes
            from.
          </p>
        )}
        {conversazione.length > 0 && (
          <AreaLettura titolo="Questions and answers" senzaOpzioni>
            {conversazione.map((uno, posto) => (
              <Risposta key={posto} domanda={uno.domanda} risposta={uno.risposta} apri={apri} />
            ))}
          </AreaLettura>
        )}
        {attesa !== '' && (
          <div className="scambio">
            <p className="domanda">{attesa}</p>
            <p role="status">Reading your pages… It takes a few seconds, sometimes a minute.</p>
          </div>
        )}
        {errore !== '' && (
          <p className="errore" role="alert">
            {errore}
          </p>
        )}
        <div ref={fondo} />
      </div>
      <form
        className="scrivi-domanda"
        onSubmit={(evento) => {
          evento.preventDefault()
          chiedi()
        }}
      >
        <label className="campo">
          <span className="nascosto">Your question</span>
          <textarea
            required
            minLength={3}
            maxLength={500}
            rows={2}
            placeholder="Why does the author say that…?"
            value={domanda}
            onChange={(evento) => setDomanda(evento.target.value)}
            onKeyDown={(evento) => {
              // Invio manda, Maiusc e Invio va a capo. Mentre si compone un carattere cinese o giapponese no
              if (evento.key === 'Enter' && !evento.shiftKey && !evento.nativeEvent.isComposing) {
                evento.preventDefault()
                evento.currentTarget.form!.requestSubmit()
              }
            }}
          />
        </label>
        <button className="bottone" disabled={spenta || attesa !== ''}>
          Ask
        </button>
        <small>{LIMITI.domande} new questions a week: this demo runs on free AI, so limits are tight.</small>
      </form>
    </div>
  )
}

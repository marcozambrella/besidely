// I pezzi che tornano dove si parla con l'AI: accanto a un documento e nella chat del consigliere.
import type { ReactNode, RefObject } from 'react'
import type { StatoAI } from './statoAI.ts'
import './PezziAI.css'

/** Perché l'AI non risponde. `intanto` dice cosa si può fare lo stesso. */
export function AIaRiposo({ stato, intanto }: { stato: StatoAI | null; intanto: string }) {
  if (stato === null) {
    return null
  }
  if (!stato.accesa) {
    return <p className="riposo">The AI is switched off right now. {intanto}</p>
  }
  if (stato.quota_finita) {
    return (
      <p className="riposo">
        The AI may be out of free requests. You can try: if it says no, you don't lose anything.
      </p>
    )
  }
  return null
}

interface ProprietaScrivi {
  testo: string
  cambia: (testo: string) => void
  manda: () => void
  ferma: boolean // l'AI è spenta, o sta già rispondendo
  esempio: string // si legge nel campo vuoto
  campo?: RefObject<HTMLTextAreaElement | null>
  children: ReactNode // sotto al campo: quante domande si hanno
}

export function ScriviDomanda(props: ProprietaScrivi) {
  return (
    <form
      className="scrivi-domanda"
      onSubmit={(evento) => {
        evento.preventDefault()
        props.manda()
      }}
    >
      <label className="campo">
        <span className="nascosto">Your question</span>
        <textarea
          ref={props.campo}
          required
          minLength={3}
          maxLength={500}
          rows={2}
          placeholder={props.esempio}
          value={props.testo}
          onChange={(evento) => props.cambia(evento.target.value)}
          onKeyDown={(evento) => {
            // Invio manda, Maiusc e Invio va a capo. Mentre si compone un carattere cinese o giapponese no
            if (evento.key === 'Enter' && !evento.shiftKey && !evento.nativeEvent.isComposing) {
              evento.preventDefault()
              if (!props.ferma) {
                evento.currentTarget.form!.requestSubmit()
              }
            }
          }}
        />
      </label>
      <button className="bottone" disabled={props.ferma}>
        Ask
      </button>
      <small>{props.children}</small>
    </form>
  )
}

/** Sotto la risposta a chi può star pensando di farsi del male: i numeri si toccano, senza doverli copiare. */
export function Numeri988() {
  return (
    <div className="fila">
      <a className="bottone" href="tel:988">
        Call 988
      </a>
      <a className="bottone" href="sms:988">
        Text 988
      </a>
      <a className="bottone chiaro" href="https://988lifeline.org" target="_blank" rel="noreferrer">
        Chat online
      </a>
    </div>
  )
}

// I pezzi che tornano in tutte le schermate: la scena con il luogo, la strada per la home, le finestre, la fiamma.
import { Component, useEffect, useRef, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { Link } from 'react-router'
import type { Oggetto, Rarita, Settimana } from './api.ts'
import { useRichieste } from './richieste.ts'
import { CASA, chiediPrima, NON_SALVATO, useTrattieni } from './ritorno.ts'
import { RARITA } from './testi.ts'
import './Poster.css'

/** Un'attesa a tutta pagina, o perché non si può andare avanti. Gli stili stanno in index.html, che la mostra per primo. */
export function Attesa({ titolo = 'Besidely', children }: { titolo?: string; children: ReactNode }) {
  return (
    <main className="risveglio">
      <div>
        <h1>{titolo}</h1>
        {children}
      </div>
    </main>
  )
}

export function Icona({ disegno }: { disegno: string }) {
  return (
    <svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true" fill="none" stroke="currentColor">
      <path d={disegno} strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

/**
 * Quante persone aspettano una risposta in quella pagina: un numero per chi guarda, una frase per chi ascolta.
 * Sulla home vale per tutte: chi è in un altro posto sa che c'è qualcuno da cui tornare.
 */
export function Numero({ pagina }: { pagina: string }) {
  const richieste = useRichieste()
  let quanti = 0
  let cosa = ''
  if (pagina === '/friends') {
    quanti = richieste.amici
    cosa = 'friend request'
  }
  if (pagina === '/groups') {
    quanti = richieste.gruppi
    cosa = 'group invite'
  }
  if (pagina === CASA) {
    quanti = richieste.amici + richieste.gruppi
    cosa = 'request'
  }
  if (quanti === 0) {
    return null
  }
  return (
    <>
      <span className="numero" aria-hidden="true">
        {quanti}
      </span>
      <span className="nascosto">
        , {quanti} {quanti === 1 ? cosa : cosa + 's'}
      </span>
    </>
  )
}

/** In alto a sinistra, in ogni pagina: la home è il centro, da lì si va dappertutto. */
export function VaiACasa() {
  return (
    <Link className="chiudi casetta" to={CASA} replace>
      <span className="nascosto">Home</span>
      <Icona disegno="M4 11l8-7 8 7M6 10v10h12V10" />
      <Numero pagina={CASA} />
    </Link>
  )
}

interface ProprietaScena {
  luogo: string // il posto del palazzo, come in Palazzo.tsx: dà i colori dei ripiani
  titolo: string
  prima?: ReactNode // la freccia che torna al posto, per chi ci sta dentro
  accanto?: ReactNode // accanto all'insegna
  classe?: string
  posti?: number // quanti posti ha il ripiano: se stanno in una fila sola il CSS li ingrandisce
  children: ReactNode
}

/** Una schermata di chi è dentro: l'insegna e poi il contenuto. Dietro si vede il palazzo. */
export function Scena({ luogo, titolo, prima, accanto, classe, posti, children }: ProprietaScena) {
  const insegna = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    document.title = titolo + ' · Besidely'
  }, [titolo])
  // il collegamento toccato non c'è più: chi usa la tastiera o ascolta riparte dal titolo del posto
  useEffect(() => insegna.current!.focus({ preventScroll: true }), [])
  const misure = { '--posti': posti } as React.CSSProperties
  return (
    <div className={'scena ' + (classe ?? '')} data-luogo={luogo} style={misure}>
      <div className="velo" />
      <header className="testata">
        <div className="fila">
          <div className="insegna">
            <VaiACasa />
            {prima}
            <h1 ref={insegna} tabIndex={-1}>
              {titolo}
            </h1>
          </div>
          {accanto}
        </div>
      </header>
      {children}
    </div>
  )
}

/**
 * Intorno a ogni scena 3D. Se un modello non arriva, o il browser non ha la grafica 3D, senza di lui sparirebbe tutta
 * la pagina: così al posto della scena c'è `invece`, o l'immagine ferma che sta sotto, e il resto continua.
 */
export class Riparo extends Component<{ invece?: ReactNode; suRotto?: () => void; children: ReactNode }> {
  state = { rotto: false }
  static getDerivedStateFromError() {
    return { rotto: true }
  }
  componentDidCatch() {
    this.props.suRotto?.()
  }
  render() {
    if (this.state.rotto) {
      return this.props.invece ?? null
    }
    return this.props.children
  }
}

/** La foto di un luogo dove si studia: solo per le lezioni. */
export function Panorama({ luogo }: { luogo: string }) {
  const foto = { '--foto': 'url(/luoghi/' + luogo + '.webp)' } as React.CSSProperties
  return <div className="panorama" style={foto} />
}

/**
 * Una finestra sopra la pagina. Si chiude anche con Esc o toccando fuori, ma se dentro c'è un modulo con qualcosa di
 * scritto prima lo si chiede: lo stesso vale per il tasto indietro.
 * `salvati`: quante volte il modulo è stato salvato davvero, se dopo la finestra resta aperta. Se il salvataggio non
 * riesce il numero non cambia, e quello che è scritto resta da salvare.
 */
export function Finestra(props: {
  titolo: string
  chiudi: () => void
  salvati?: number
  children: ReactNode
}) {
  const finestra = useRef<HTMLDialogElement>(null)
  const salvati = props.salvati ?? 0
  const [scrittoDopo, setScrittoDopo] = useState<number | null>(null) // dopo quale salvataggio si è scritto
  const scritto = scrittoDopo === salvati
  useTrattieni(scritto ? NON_SALVATO : null)

  function chiudiSePuoi() {
    const chiudi = () => finestra.current!.close()
    if (!scritto || !chiediPrima(chiudi, true)) {
      chiudi()
    }
  }

  /** Conta solo quello che poi si manda: le altre scelte, e le foto, valgono da subito. */
  function suModifica(evento: FormEvent) {
    const campo = evento.target as HTMLInputElement
    if (campo.type !== 'file' && campo.closest('form') !== null) {
      setScrittoDopo(salvati)
    }
  }

  useEffect(() => {
    finestra.current!.showModal()
  }, [])
  return (
    <dialog
      ref={finestra}
      className="cartellino finestra"
      aria-label={props.titolo}
      onClose={props.chiudi}
      onCancel={(evento) => {
        if (evento.target !== finestra.current) {
          return // è chi ha annullato la scelta di una foto
        }
        evento.preventDefault()
        chiudiSePuoi()
      }}
      onInput={suModifica}
      onClick={(evento) => {
        if (evento.target === finestra.current) {
          const bordi = finestra.current.getBoundingClientRect()
          const dentroX = evento.clientX >= bordi.left && evento.clientX <= bordi.right
          const dentroY = evento.clientY >= bordi.top && evento.clientY <= bordi.bottom
          if (!dentroX || !dentroY) {
            chiudiSePuoi()
          }
        }
      }}
    >
      <header>
        <h2>{props.titolo}</h2>
        <button className="chiudi" aria-label="Close" onClick={chiudiSePuoi}>
          <Icona disegno="M6 6l12 12M18 6L6 18" />
        </button>
      </header>
      <div className="corpo">{props.children}</div>
    </dialog>
  )
}

/** Le scelte una accanto all'altra. Il valore è sempre testo, come vuole l'HTML. */
export function Scelta(props: {
  titolo: string
  nome: string
  voci: { valore: string; testo: string }[]
  scelto: string
  cambia: (valore: string) => void
}) {
  return (
    <fieldset className="scelta">
      <legend>{props.titolo}</legend>
      <div>
        {props.voci.map((voce) => (
          <label key={voce.valore}>
            <input
              type="radio"
              name={props.nome}
              value={voce.valore}
              checked={props.scelto === voce.valore}
              onChange={() => props.cambia(voce.valore)}
            />
            {voce.testo}
          </label>
        ))}
      </div>
    </fieldset>
  )
}

/** Quali pagine di un PDF deve leggere l'AI. */
export function SceltaPagine(props: {
  da: number
  a: number
  totale: number
  setDa: (numero: number) => void
  setA: (numero: number) => void
  children?: ReactNode // sotto ai numeri
}) {
  return (
    <fieldset className="da-a">
      <legend>Pages</legend>
      <div className="fila">
        <label>
          From
          <input
            type="number"
            min={1}
            max={props.totale}
            value={props.da}
            onChange={(evento) => props.setDa(Number(evento.target.value))}
          />
        </label>
        <label>
          to
          <input
            type="number"
            min={1}
            max={props.totale}
            value={props.a}
            onChange={(evento) => props.setA(Number(evento.target.value))}
          />
        </label>
        <span>of {props.totale}</span>
      </div>
      {props.children}
    </fieldset>
  )
}

/** I giudici della gara hanno un codice che toglie i limiti personali. Se è sbagliato il server lo ignora. */
export function CampoGiudici({ valore, cambia }: { valore: string; cambia: (codice: string) => void }) {
  return (
    <details className="codice-giudici">
      <summary>I have a judge code</summary>
      <label className="campo">
        <span className="nascosto">Judge code</span>
        <input
          maxLength={100}
          autoComplete="off"
          value={valore}
          onChange={(evento) => cambia(evento.target.value)}
        />
      </label>
    </details>
  )
}

/** Un codice da dare agli altri, grande e con il pulsante per copiarlo. */
/** Un codice da dare a qualcuno. Si copia tutto l'invito: un codice da solo non dice dove usarlo. */
export function Codice({ codice, invito }: { codice: string; invito: string }) {
  const [copiato, setCopiato] = useState(false)
  async function copia() {
    await navigator.clipboard.writeText(invito)
    setCopiato(true)
    setTimeout(() => setCopiato(false), 2000)
  }
  return (
    <div className="codice">
      <strong>{codice}</strong>
      <button type="button" className="bottone chiaro piccolo" onClick={copia}>
        <span aria-live="polite">{copiato ? 'Copied' : 'Copy invite'}</span>
      </button>
    </div>
  )
}

/** Una foto fermata dal controllo automatico: si può chiedere subito il secondo controllo, più attento. */
export function FotoFermata(props: { messaggio: string; ricorri: () => void; invio: boolean }) {
  return (
    <div className="fermata" role="alert">
      <p>{props.messaggio}</p>
      <button type="button" className="bottone chiaro piccolo" disabled={props.invio} onClick={props.ricorri}>
        {props.invio ? 'Taking a closer look…' : 'Ask for a second check'}
      </button>
    </div>
  )
}

// i contorni della fiamma, con il centro in basso a 0,0
const FUORI =
  'M0 0C-12 0-18-8-18-17c0-8 5-12 7-20 3 2 5 5 5 8 3-5 5-12 3-20 9 5 14 13 15 20 2-1 3-3 3-6 3 5 4 11 4 17C19-8 12 0 0 0Z'
const DENTRO = 'M0-1c-7 0-10-5-10-10 0-6 5-9 7-16 6 4 13 9 13 16 0 6-4 10-10 10Z'

/** Solo il numero dei giorni di fila, dove la settimana non serve. */
export function Fiammella({ streak }: { streak: number }) {
  return (
    <span className="fiamma">
      <svg viewBox="0 0 40 50" width="18" height="22" aria-hidden="true">
        <path d={FUORI} transform="translate(20 49)" fill="#F0682B" />
        <path d={DENTRO} transform="translate(20 49)" fill="#FFD35C" />
      </svg>
      {streak}
      <span className="nascosto"> days in a row</span>
    </span>
  )
}

/**
 * La fiamma di una streak: nasce piccola a inizio settimana e arriva grande quando i giorni sono completi.
 * Senza streak è grigia.
 */
export function Fiamma(props: { streak: number; settimana: Settimana; alta?: number }) {
  const { streak, settimana } = props
  const alta = props.alta ?? 34 // pixel quando è completa
  const quota = Math.min(settimana.fatti / settimana.obiettivo, 1)
  const grandezza = 0.5 + 0.5 * quota
  let fuori = '#F0682B'
  let dentro = '#FFD35C'
  if (streak === 0) {
    fuori = '#8D9AA0'
    dentro = '#CBD3D4'
  }
  let frase = streak + ' day streak, ' + settimana.fatti + ' of ' + settimana.obiettivo + ' days this week'
  if (streak === 0) {
    frase = 'No streak yet, ' + settimana.fatti + ' of ' + settimana.obiettivo + ' days this week'
  }
  return (
    <span className="fiamma" title={frase}>
      <span className="nascosto">{frase}</span>
      <svg viewBox="0 0 40 50" width={alta * 0.8} height={alta} aria-hidden="true">
        <g transform={'translate(20 49) scale(' + grandezza + ')'}>
          <path d={FUORI} fill={fuori} />
          <path d={DENTRO} fill={dentro} />
        </g>
      </svg>
      <span aria-hidden="true">{streak}</span>
    </span>
  )
}

export function Monete({ quante }: { quante: number }) {
  return (
    <span className="monete">
      {quante.toLocaleString('en-US')}
      <span className="nascosto"> {quante === 1 ? 'coin' : 'coins'}</span>
    </span>
  )
}

/** Il cartellino della rarità: il colore, ma anche la parola e fino a sei rombi. */
export function CartellinoRarita({ rarita }: { rarita: Rarita }) {
  const voce = RARITA[rarita]
  const rombi = []
  for (let numero = 0; numero < voce.rombi; numero++) {
    rombi.push(<i key={numero} />)
  }
  return (
    <span className="rarita" data-rarita={rarita}>
      <span aria-hidden="true">{rombi}</span>
      {voce.nome}
    </span>
  )
}

/** Le foto le fa modelli3d/crea_modelli.py; i poster sono disegnati in Poster.css. */
export function FotoOggetto({ oggetto }: { oggetto: Oggetto }) {
  if (oggetto.posto === 'banner') {
    return (
      <span className="quadro">
        <span className={'poster ' + oggetto.id} />
      </span>
    )
  }
  return <img src={'/negozio/' + oggetto.id + '.webp'} width="288" height="288" alt="" loading="lazy" />
}

// Quello che l'AI ricava da un documento: risposta con le citazioni, mappa, schema, flashcard e quiz.
// Qui si mostra soltanto. `apri` porta alla pagina del documento da cui viene ogni cosa.
import { useState } from 'react'
import type { Flashcard, Mappa, Quiz, RispostaDocumento, Schema } from './api.ts'
import { Icona } from './Pezzi.tsx'
import { Numeri988 } from './PezziAI.tsx'
import './Materiali.css'

/** La frase c'è solo nelle citazioni: chi apre la pagina può segnarla. */
export type Apri = (pagina: number, frase?: string) => void

function Pagina({ numero, apri }: { numero: number; apri: Apri }) {
  return (
    <button type="button" className="pagina" onClick={() => apri(numero)}>
      Page {numero}
    </button>
  )
}

// ---------- Domanda e risposta ----------

export function Risposta(props: { domanda: string; risposta: RispostaDocumento; apri: Apri }) {
  return (
    <div className="scambio">
      <p className="domanda">{props.domanda}</p>
      <div className="risposta">
        <p>{props.risposta.risposta}</p>
        {props.risposta.pericolo === true && <Numeri988 />}
        {props.risposta.citazioni.map((citazione) => (
          <blockquote key={citazione.pagina + citazione.frase}>
            {citazione.frase}{' '}
            <Pagina numero={citazione.pagina} apri={(numero) => props.apri(numero, citazione.frase)} />
          </blockquote>
        ))}
      </div>
    </div>
  )
}

// ---------- Mappa ----------

interface Ramo {
  id: string
  testo: string
  pagina: number
  relazione: string
  ripetuto: boolean // il concetto ha già il suo posto altrove: qui si scrive solo il nome
  figli: Ramo[]
}

/** Da concetti e frecce a un albero: ogni concetto sta dove lo si incontra prima partendo dall'inizio. */
function creaAlbero(mappa: Mappa): Ramo[] {
  const conFreccia = new Set<string>()
  for (const arco of mappa.archi) {
    conFreccia.add(arco.a)
  }
  // prima chi non ha frecce in arrivo; gli altri servono solo se le frecce girano in tondo
  const partenze = mappa.nodi.filter((nodo) => !conFreccia.has(nodo.id))
  for (const nodo of mappa.nodi) {
    if (conFreccia.has(nodo.id)) {
      partenze.push(nodo)
    }
  }

  const radici: Ramo[] = []
  const messi = new Set<string>()
  for (const partenza of partenze) {
    if (messi.has(partenza.id)) {
      continue
    }
    messi.add(partenza.id)
    const radice: Ramo = { ...partenza, relazione: '', ripetuto: false, figli: [] }
    radici.push(radice)
    const daVisitare = [radice]
    while (daVisitare.length > 0) {
      const ramo = daVisitare.shift()!
      for (const arco of mappa.archi) {
        const nodo = mappa.nodi.find((altro) => altro.id === arco.a)
        if (arco.da !== ramo.id || nodo === undefined) {
          continue
        }
        const figlio: Ramo = { ...nodo, relazione: arco.relazione, ripetuto: messi.has(nodo.id), figli: [] }
        ramo.figli.push(figlio)
        if (!figlio.ripetuto) {
          messi.add(nodo.id)
          daVisitare.push(figlio)
        }
      }
    }
  }
  return radici
}

function Rami({ rami, apri }: { rami: Ramo[]; apri: Apri }) {
  return (
    <ul>
      {rami.map((ramo) => (
        <li key={ramo.relazione + ramo.id}>
          {ramo.relazione !== '' && <span className="relazione">{ramo.relazione}</span>}
          <span className={ramo.ripetuto ? 'concetto ripetuto' : 'concetto'}>
            {ramo.testo}
            {!ramo.ripetuto && <Pagina numero={ramo.pagina} apri={apri} />}
          </span>
          {ramo.figli.length > 0 && <Rami rami={ramo.figli} apri={apri} />}
        </li>
      ))}
    </ul>
  )
}

export function MappaConcettuale({ mappa, apri }: { mappa: Mappa; apri: Apri }) {
  return (
    <div className="mappa" tabIndex={0} role="group" aria-label="Concept map">
      <Rami rami={creaAlbero(mappa)} apri={apri} />
    </div>
  )
}

// ---------- Schema ----------

export function SchemaPunti({ schema, apri }: { schema: Schema; apri: Apri }) {
  return (
    <ol className="schema">
      {schema.punti.map((punto) => (
        <li key={punto.testo}>
          <h3>{punto.testo}</h3>
          <ul>
            {punto.figli.map((figlio) => (
              <li key={figlio.testo}>
                {figlio.testo} <Pagina numero={figlio.pagina} apri={apri} />
              </li>
            ))}
          </ul>
        </li>
      ))}
    </ol>
  )
}

// ---------- Flashcard ----------

export function Mazzetto({ flashcard, apri }: { flashcard: Flashcard; apri: Apri }) {
  const [quale, setQuale] = useState(0)
  const [girata, setGirata] = useState(false)
  const carta = flashcard.carte[quale]
  const ultima = quale === flashcard.carte.length - 1

  function vai(numero: number) {
    setQuale(numero)
    setGirata(false)
  }

  return (
    <div className="mazzetto">
      {/* la chiave nuova fa ripartire la carta dal davanti, senza farla girare all'indietro con la risposta in vista */}
      <button
        type="button"
        className={girata ? 'carta girata' : 'carta'}
        key={carta.id}
        onClick={() => setGirata(!girata)}
      >
        <span className="faccia" aria-hidden={girata}>
          {carta.fronte}
          <small>Tap to see the answer</small>
        </span>
        <span className="faccia retro" aria-hidden={!girata}>
          {carta.retro}
        </span>
      </button>
      <div className="comandi">
        <button className="bottone chiaro piccolo" disabled={quale === 0} onClick={() => vai(quale - 1)}>
          Back
        </button>
        <span>
          {quale + 1} of {flashcard.carte.length}
        </span>
        <button className="bottone piccolo" onClick={() => vai(ultima ? 0 : quale + 1)}>
          {ultima ? 'Start over' : 'Next card'}
        </button>
        <Pagina numero={carta.pagina} apri={apri} />
      </div>
    </div>
  )
}

// ---------- Quiz ----------

export function QuizDaFare({ quiz, apri }: { quiz: Quiz; apri: Apri }) {
  const [quale, setQuale] = useState(0)
  const [scelta, setScelta] = useState<number | null>(null)
  const [giuste, setGiuste] = useState(0)

  if (quale === quiz.domande.length) {
    return (
      <div className="quiz">
        <h3 role="status">
          You got {giuste} of {quiz.domande.length} right.
        </h3>
        <button
          className="bottone"
          onClick={() => {
            setQuale(0)
            setGiuste(0)
          }}
        >
          Take it again
        </button>
      </div>
    )
  }

  const domanda = quiz.domande[quale]
  const ultima = quale === quiz.domande.length - 1

  function rispondi(numero: number) {
    setScelta(numero)
    if (numero === domanda.giusta) {
      setGiuste(giuste + 1)
    }
  }

  function classeDi(numero: number): string {
    if (scelta !== null && numero === domanda.giusta) {
      return 'giusta'
    }
    if (numero === scelta) {
      return 'sbagliata'
    }
    return ''
  }

  return (
    <div className="quiz">
      <p className="conto">
        Question {quale + 1} of {quiz.domande.length}
      </p>
      <h3>{domanda.testo}</h3>
      <ul>
        {domanda.scelte.map((testo, numero) => (
          <li key={testo}>
            <button className={classeDi(numero)} disabled={scelta !== null} onClick={() => rispondi(numero)}>
              {testo}
              {classeDi(numero) === 'giusta' && <Icona disegno="M4 12.5l5.5 5.5L20 6.5" />}
              {classeDi(numero) === 'sbagliata' && <Icona disegno="M6 6l12 12M18 6L6 18" />}
            </button>
          </li>
        ))}
      </ul>
      {scelta !== null && (
        <div className="spiegazione" role="status">
          <p>
            <strong>{scelta === domanda.giusta ? 'Right.' : 'Not this one.'}</strong> {domanda.spiegazione}{' '}
            <Pagina numero={domanda.pagina} apri={apri} />
          </p>
          <button
            className="bottone"
            onClick={() => {
              setQuale(quale + 1)
              setScelta(null)
            }}
          >
            {ultima ? 'See your score' : 'Next question'}
          </button>
        </div>
      )}
    </div>
  )
}

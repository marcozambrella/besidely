// Gli attrezzi di studio di una stanza: mappe, schemi, flashcard e quiz, fatti dall'AI da un PDF oppure a mano.
// Sta di lato, si apre e si chiude: sotto ai PDF dell'aula con PannelloStudio, accanto a un PDF aperto in AiutoAI.tsx.
import { useCallback, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import {
  creaMappa,
  creaMazzo,
  ErroreServer,
  generaMateriale,
  leggiDocumenti,
  leggiMappe,
  leggiMateriali,
  leggiMazzi,
} from './api.ts'
import type { Documento, Mappa, MappaMia, Materiali, Mazzo as MazzoMio, TipoMateriale } from './api.ts'
import { LIMITI } from './documenti.ts'
import { AreaLettura } from './Lettura.tsx'
import { mappaNuova } from './mappe.ts'
import { MappaAMano } from './Mappe.tsx'
import { MappaConcettuale, Mazzetto, QuizDaFare, SchemaPunti } from './Materiali.tsx'
import { Mazzo } from './Mazzi.tsx'
import { AIaRiposo } from './PezziAI.tsx'
import { Icona } from './Pezzi.tsx'
import { useStatoAI } from './statoAI.ts'
import { messaggioDi } from './testi.ts'
import './Attrezzi.css'

const ATTREZZI: Record<TipoMateriale, { nome: string; serve: string; disegno: string }> = {
  mappa: {
    nome: 'Concept map',
    serve: 'See how the ideas connect',
    disegno: 'M9 4h6v4H9zM3 16h6v4H3zM15 16h6v4h-6zM12 8v4M6 16v-4h12v4',
  },
  schema: {
    nome: 'Outline',
    serve: 'The main points, in order',
    disegno: 'M4 5h.1M8 5h12M8 10h.1M12 10h8M4 15h.1M8 15h12M8 20h.1M12 20h8',
  },
  flashcard: {
    nome: 'Flashcards',
    serve: 'Remember it for longer',
    disegno: 'M7 7V4h14v11h-3M3 8h14v12H3z',
  },
  quiz: {
    nome: 'Quiz',
    serve: 'Find out what you know',
    disegno: 'M4 7l2 2 3-4M13 7h7M4 17l2 2 3-4M13 17h7',
  },
}
const TIPI: TipoMateriale[] = ['mappa', 'schema', 'flashcard', 'quiz']

/** Dalla citazione alla pagina: chi ospita gli attrezzi sa come aprire quel documento. */
export type ApriPagina = (idDocumento: string, pagina: number) => void

// cosa si vede nel pannello
type Vista =
  | { cosa: 'elenco' }
  | { cosa: 'nuovo'; tipo: TipoMateriale }
  | { cosa: 'documento'; id: string; tipo: TipoMateriale } // quello che l'AI ha ricavato da un PDF
  | { cosa: 'mappa'; id: string }
  | { cosa: 'mazzo'; id: string }

// ---------- Il pannello della stanza ----------

interface ProprietaPannello {
  idAula: string | null // null = "just me"
  apriPagina: ApriPagina
}

export function PannelloStudio({ idAula, apriPagina }: ProprietaPannello) {
  const [aperto, setAperto] = useState(false)
  const linguetta = useRef<HTMLButtonElement>(null)
  const pannello = useRef<HTMLElement>(null)

  function apri() {
    setAperto(true)
    setTimeout(() => pannello.current?.focus(), 0) // chi usa la tastiera continua da dentro
  }

  function chiudi() {
    setAperto(false)
    setTimeout(() => linguetta.current?.focus(), 0) // la linguetta torna in pagina subito dopo
  }

  return (
    <>
      <button className="linguetta-studio" ref={linguetta} hidden={aperto} onClick={apri}>
        Study tools
      </button>
      <aside
        className="pannello-studio"
        ref={pannello}
        tabIndex={-1}
        aria-label="Study tools"
        hidden={!aperto}
      >
        <button className="chiudi" aria-label="Close the study tools" onClick={chiudi}>
          <Icona disegno="M6 6l12 12M18 6L6 18" />
        </button>
        <Attrezzi idAula={idAula} aperto={aperto} apriPagina={apriPagina} />
      </aside>
    </>
  )
}

// ---------- Gli attrezzi ----------

interface ProprietaAttrezzi {
  idAula?: string | null // con un PDF aperto accanto non serve: è quella del PDF
  idDocumento?: string // il PDF aperto accanto: si parte da quello
  aperto: boolean
  apriPagina: ApriPagina
}

export function Attrezzi(props: ProprietaAttrezzi) {
  const { idDocumento, aperto, apriPagina } = props
  const [idAula, setIdAula] = useState(props.idAula ?? null)
  const [vista, setVista] = useState<Vista>({ cosa: 'elenco' })
  const [largo, setLargo] = useState(false)
  const [documenti, setDocumenti] = useState<Documento[]>([])
  const [mappe, setMappe] = useState<MappaMia[]>([])
  const [mazzi, setMazzi] = useState<MazzoMio[]>([])
  const [pronto, setPronto] = useState(false)
  const [errore, setErrore] = useState('')

  const carica = useCallback(async () => {
    try {
      const [tutti, nuoveMappe, nuoviMazzi] = await Promise.all([
        leggiDocumenti(),
        leggiMappe(),
        leggiMazzi(),
      ])
      let aula = props.idAula ?? null
      const accanto = tutti.find((documento) => documento.id === idDocumento)
      if (accanto !== undefined) {
        aula = accanto.id_aula
      }
      setIdAula(aula)
      setDocumenti(tutti.filter((documento) => documento.id_aula === aula && documento.pronto))
      setMappe(nuoveMappe.filter((mappa) => mappa.id_aula === aula))
      setMazzi(nuoviMazzi.filter((mazzo) => mazzo.id_aula === aula))
      setErrore('')
      setPronto(true)
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }, [props.idAula, idDocumento])

  // ogni volta che si apre: intanto un compagno può aver aggiunto qualcosa
  useEffect(() => {
    if (aperto) {
      const primo = setTimeout(carica, 0)
      return () => clearTimeout(primo)
    }
  }, [aperto, carica])

  function torna() {
    setVista({ cosa: 'elenco' })
    setLargo(false)
    carica()
  }

  function apriMappa(id: string) {
    setVista({ cosa: 'mappa', id })
    carica() // la mappa nuova entra nell'elenco, e il titolo prende il suo nome
  }

  let titolo = 'Study tools'
  if (vista.cosa === 'nuovo') {
    titolo = 'New ' + ATTREZZI[vista.tipo].nome.toLowerCase()
  }
  if (vista.cosa === 'documento') {
    titolo = ATTREZZI[vista.tipo].nome
  }
  if (vista.cosa === 'mappa') {
    titolo = mappe.find((mappa) => mappa.id === vista.id)?.nome ?? 'Concept map'
  }
  if (vista.cosa === 'mazzo') {
    titolo = mazzi.find((mazzo) => mazzo.id === vista.id)?.nome ?? 'Flashcards'
  }

  return (
    <div className={largo ? 'attrezzi-studio largo' : 'attrezzi-studio'}>
      <header>
        {vista.cosa !== 'elenco' && (
          <button className="chiudi" aria-label="All study tools" onClick={torna}>
            <Icona disegno="M15 5l-7 7 7 7" />
          </button>
        )}
        <h2>{titolo}</h2>
        {vista.cosa !== 'elenco' && vista.cosa !== 'nuovo' && (
          <button className="bottone chiaro piccolo allarga" onClick={() => setLargo(!largo)}>
            {largo ? 'Smaller' : 'Bigger'}
          </button>
        )}
      </header>
      <div className="corpo-studio">
        {errore !== '' && (
          <div className="errore" role="alert">
            <p>{errore}</p>
            <button className="bottone chiaro piccolo" onClick={carica}>
              Try again
            </button>
          </div>
        )}
        {vista.cosa === 'elenco' && (
          <>
            <Scaffale nuovo={(tipo) => setVista({ cosa: 'nuovo', tipo })} />
            {pronto && (
              <GiaFatti
                documenti={documenti}
                mappe={mappe}
                mazzi={mazzi}
                idDocumento={idDocumento}
                apri={setVista}
              />
            )}
          </>
        )}
        {vista.cosa === 'nuovo' && pronto && (
          <>
            <ConAI
              tipo={vista.tipo}
              documenti={documenti}
              idDocumento={idDocumento}
              fatto={async (id, tipo) => {
                await carica()
                setVista({ cosa: 'documento', id, tipo })
              }}
            />
            {(vista.tipo === 'mappa' || vista.tipo === 'flashcard') && (
              <AMano
                tipo={vista.tipo}
                idAula={idAula}
                creata={(nuova) => {
                  setVista(nuova)
                  carica()
                }}
              />
            )}
          </>
        )}
        {vista.cosa === 'documento' && (
          <Fatto
            key={vista.id + vista.tipo}
            id={vista.id}
            tipo={vista.tipo}
            titolo={documenti.find((documento) => documento.id === vista.id)?.titolo ?? ''}
            mazzo={mazzi.find((mazzo) => mazzo.id_documento === vista.id)}
            idAula={idAula}
            apriPagina={apriPagina}
            apriMappa={apriMappa}
            tolto={torna}
          />
        )}
        {vista.cosa === 'mappa' && (
          <MappaAMano key={vista.id} id={vista.id} tolta={torna} apriCopia={apriMappa} />
        )}
        {vista.cosa === 'mazzo' && <Mazzo key={vista.id} id={vista.id} tolto={torna} />}
      </div>
    </div>
  )
}

// ---------- Cosa si può fare, e cosa c'è già ----------

function Scaffale({ nuovo }: { nuovo: (tipo: TipoMateriale) => void }) {
  return (
    <ul className="scaffale">
      {TIPI.map((tipo) => (
        <li key={tipo}>
          <button onClick={() => nuovo(tipo)}>
            <Icona disegno={ATTREZZI[tipo].disegno} />
            <strong>{ATTREZZI[tipo].nome}</strong>
            <small>{ATTREZZI[tipo].serve}</small>
          </button>
        </li>
      ))}
    </ul>
  )
}

/** Le carte da rivedere oggi, scritte sempre uguali: "1 card to review today". */
function daRivedere(quante: number): string {
  if (quante === 0) {
    return 'nothing to review today'
  }
  return quante + (quante === 1 ? ' card' : ' cards') + ' to review today'
}

interface Voce {
  chiave: string
  tipo: TipoMateriale
  nome: string
  sotto: string
  vista: Vista
}

interface ProprietaGiaFatti {
  documenti: Documento[]
  mappe: MappaMia[]
  mazzi: MazzoMio[]
  idDocumento?: string
  apri: (vista: Vista) => void
}

function GiaFatti({ documenti, mappe, mazzi, idDocumento, apri }: ProprietaGiaFatti) {
  const voci: Voce[] = []
  for (const mazzo of mazzi) {
    voci.push({
      chiave: mazzo.id,
      tipo: 'flashcard',
      nome: mazzo.nome,
      sotto: 'Flashcards, ' + daRivedere(mazzo.da_ripassare),
      vista: { cosa: 'mazzo', id: mazzo.id },
    })
  }
  for (const mappa of mappe) {
    voci.push({
      chiave: mappa.id,
      tipo: 'mappa',
      nome: mappa.nome,
      sotto: 'Concept map by ' + mappa.creata_da,
      vista: { cosa: 'mappa', id: mappa.id },
    })
  }
  for (const documento of documenti) {
    for (const tipo of documento.materiali) {
      if (tipo === 'flashcard') {
        continue // c'è già il suo mazzo
      }
      const voce: Voce = {
        chiave: documento.id + tipo,
        tipo,
        nome: documento.titolo,
        sotto: ATTREZZI[tipo].nome + ' made by the AI',
        vista: { cosa: 'documento', id: documento.id, tipo },
      }
      // prima quelli del PDF che si sta leggendo
      if (documento.id === idDocumento) {
        voci.unshift(voce)
      } else {
        voci.push(voce)
      }
    }
  }

  return (
    <>
      <h3>In this room</h3>
      {voci.length === 0 && <p>Nothing yet. Pick a tool above and make the first one.</p>}
      <ul className="gia-fatti">
        {voci.map((voce) => (
          <li key={voce.chiave}>
            <button onClick={() => apri(voce.vista)}>
              <Icona disegno={ATTREZZI[voce.tipo].disegno} />
              <strong>{voce.nome}</strong>
              <small>{voce.sotto}</small>
            </button>
          </li>
        ))}
      </ul>
    </>
  )
}

// ---------- Farne uno nuovo ----------

const ATTESA_COMPAGNO = 5000 // millisecondi tra uno sguardo e l'altro, se lo sta già creando un compagno
const SGUARDI = 24 // due minuti in tutto

/** Aspetta quello che un compagno ha chiesto un attimo prima. */
async function aspettaCompagno(id: string, tipo: TipoMateriale) {
  for (let volta = 0; volta < SGUARDI; volta++) {
    await new Promise((passata) => setTimeout(passata, ATTESA_COMPAGNO))
    const materiali = await leggiMateriali(id)
    if (materiali[tipo] !== null) {
      return
    }
  }
  throw new ErroreServer('in_preparazione', 'This is taking longer than usual. Please try again.')
}

async function creaOAspetta(id: string, tipo: TipoMateriale) {
  try {
    await generaMateriale(id, tipo)
  } catch (guasto) {
    if (guasto instanceof ErroreServer && guasto.codice === 'in_preparazione') {
      await aspettaCompagno(id, tipo)
    } else {
      throw guasto
    }
  }
}

interface ProprietaConAI {
  tipo: TipoMateriale
  documenti: Documento[]
  idDocumento?: string
  fatto: (id: string, tipo: TipoMateriale) => void
}

function ConAI({ tipo, documenti, idDocumento, fatto }: ProprietaConAI) {
  const stato = useStatoAI(true)
  const [scelto, setScelto] = useState(idDocumento ?? documenti[0]?.id)
  const [attesa, setAttesa] = useState(false)
  const [errore, setErrore] = useState('')
  const documento = documenti.find((altro) => altro.id === scelto)

  if (documento === undefined) {
    return (
      <Modo titolo="With the AI">
        <p>Add a PDF to this room first: the AI makes it from your pages.</p>
      </Modo>
    )
  }

  async function crea() {
    setAttesa(true)
    setErrore('')
    try {
      await creaOAspetta(scelto, tipo)
      fatto(scelto, tipo)
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
      setAttesa(false)
    }
  }

  const giaFatto = documento.materiali.includes(tipo)
  const spenta = stato !== null && !stato.accesa
  return (
    <Modo titolo="With the AI">
      <AIaRiposo stato={stato} intanto="What's already in this room still opens." />
      <label className="campo">
        <span>From which PDF?</span>
        <select value={scelto} disabled={attesa} onChange={(evento) => setScelto(evento.target.value)}>
          {documenti.map((altro) => (
            <option key={altro.id} value={altro.id}>
              {altro.titolo}
            </option>
          ))}
        </select>
      </label>
      {errore !== '' && (
        <p className="errore" role="alert">
          {errore}
        </p>
      )}
      {giaFatto && (
        <button className="bottone" onClick={() => fatto(scelto, tipo)}>
          Open the one you have
        </button>
      )}
      {!giaFatto && (
        <>
          <button className="bottone" disabled={attesa || spenta} onClick={crea}>
            {attesa ? 'Reading your pages…' : 'Make it'}
          </button>
          {attesa && <p role="status">It can take a minute.</p>}
          <small>
            {LIMITI.materiali} a week, counting maps, outlines, flashcards and quizzes together: this demo
            runs on free AI, so limits are tight.
          </small>
        </>
      )}
    </Modo>
  )
}

const DA_ZERO = {
  mappa: { campo: 'What is it about?', esempio: 'The French Revolution', bottone: 'Start a map' },
  flashcard: { campo: 'Name of the deck', esempio: 'Spanish verbs', bottone: 'Start a deck' },
}

interface ProprietaAMano {
  tipo: 'mappa' | 'flashcard'
  idAula: string | null
  creata: (vista: Vista) => void
}

function AMano({ tipo, idAula, creata }: ProprietaAMano) {
  const [nome, setNome] = useState('')
  const [invio, setInvio] = useState(false)
  const [errore, setErrore] = useState('')
  const testi = DA_ZERO[tipo]

  async function crea() {
    setInvio(true)
    const pulito = nome.trim()
    try {
      if (tipo === 'mappa') {
        const { id } = await creaMappa(pulito, idAula, mappaNuova(pulito))
        creata({ cosa: 'mappa', id })
      } else {
        const { id } = await creaMazzo(pulito, idAula)
        creata({ cosa: 'mazzo', id })
      }
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
      setInvio(false)
    }
  }

  return (
    <Modo titolo="By hand">
      <form
        className="idea"
        onSubmit={(evento) => {
          evento.preventDefault()
          crea()
        }}
      >
        <label className="campo">
          <span>{testi.campo}</span>
          <input
            required
            pattern=".*\S.*"
            maxLength={80}
            placeholder={testi.esempio}
            value={nome}
            onChange={(evento) => setNome(evento.target.value)}
          />
        </label>
        {errore !== '' && (
          <p className="errore" role="alert">
            {errore}
          </p>
        )}
        <button className="bottone chiaro" disabled={invio}>
          {testi.bottone}
        </button>
      </form>
    </Modo>
  )
}

function Modo({ titolo, children }: { titolo: string; children: ReactNode }) {
  return (
    <section className="modo">
      <h3>{titolo}</h3>
      {children}
    </section>
  )
}

// ---------- Quello che ha fatto l'AI ----------

interface ProprietaFatto {
  id: string // del documento
  tipo: TipoMateriale
  titolo: string
  mazzo?: MazzoMio // le flashcard del documento
  idAula: string | null
  apriPagina: ApriPagina
  apriMappa: (id: string) => void
  tolto: () => void
}

function Fatto({ id, tipo, titolo, mazzo, idAula, apriPagina, apriMappa, tolto }: ProprietaFatto) {
  const [materiali, setMateriali] = useState<Materiali | null>(null)
  const [errore, setErrore] = useState('')

  useEffect(() => {
    leggiMateriali(id).then(setMateriali, (guasto) => setErrore(messaggioDi(guasto)))
  }, [id])

  async function copia(mappa: Mappa) {
    try {
      const nuova = await creaMappa(titolo.slice(0, 80), idAula, mappa)
      apriMappa(nuova.id)
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }

  function apri(pagina: number) {
    apriPagina(id, pagina)
  }

  // le flashcard sono un mazzo vero: si aprono lì, dove si possono anche ripassare
  if (tipo === 'flashcard' && mazzo !== undefined) {
    return <Mazzo id={mazzo.id} tolto={tolto} />
  }
  if (errore !== '') {
    return (
      <p className="errore" role="alert">
        {errore}
      </p>
    )
  }
  if (materiali === null) {
    return <p role="status">Opening…</p>
  }
  const { mappa, schema, flashcard, quiz } = materiali
  return (
    <>
      <AreaLettura titolo={ATTREZZI[tipo].nome + ', ' + titolo}>
        {tipo === 'mappa' && mappa !== null && <MappaConcettuale mappa={mappa} apri={apri} />}
        {tipo === 'schema' && schema !== null && <SchemaPunti schema={schema} apri={apri} />}
        {tipo === 'flashcard' && flashcard !== null && <Mazzetto flashcard={flashcard} apri={apri} />}
        {tipo === 'quiz' && quiz !== null && <QuizDaFare quiz={quiz} apri={apri} />}
      </AreaLettura>
      {tipo === 'mappa' && mappa !== null && (
        <button className="bottone chiaro" onClick={() => copia(mappa)}>
          Make my own copy to change
        </button>
      )}
    </>
  )
}

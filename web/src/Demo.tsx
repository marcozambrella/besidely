// La pagina da provare senza registrarsi. Gira tutta nel browser: funziona anche mentre il server si sveglia.
// I compagni sono finti e la pagina lo dice. Gli esempi dell'AI sono veri, preparati prima.
import { lazy, Suspense, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { svegliaServer } from './api.ts'
import type { Avatar, Flashcard, Mappa, Quiz, RispostaDocumento, Schema } from './api.ts'
import catalogo from './catalogo.json'
import { AreaLettura } from './Lettura.tsx'
import { MappaConcettuale, Mazzetto, QuizDaFare, Risposta, SchemaPunti } from './Materiali.tsx'
import { Fiamma, Monete, Panorama, Riparo, Scelta } from './Pezzi.tsx'
import { applicaPreferenze, ContestoPreferenze, INIZIALI } from './preferenze.ts'
import type { Preferenze } from './preferenze.ts'
import { ProvaTua } from './ProvaTua.tsx'
import { Fotografo, Ritratto } from './Ritratto.tsx'
import type { InClasse } from './Scene3D.tsx'
import { useCalma, useStretto } from './schermo.ts'
import './Demo.css'

const Classe = lazy(() => import('./Scene3D.tsx').then((modulo) => ({ default: modulo.Classe })))

const DURATA = 15 // secondi
const MONETE = 2000 // quante bastano per un oggetto solo: nell'app vera se ne prende una al minuto
const FESTA = 4000 // millisecondi
const IN_VENDITA = ['cappello_da_laurea', 'cappello_da_mago']
const PDF = '/esempio/camus.pdf'

const IO: Avatar = {
  pelle: 'ambrata',
  capelli: 'ricci',
  colore_capelli: 'castano',
  maglia: '#1F5C57',
  maniche: '#F3E7D3',
  pantaloni: '#B9A88C',
  occhi_grandezza: 40,
  colore_occhi: 'nocciola',
  sopracciglia: 'folte',
  sopracciglia_grandezza: -40,
  naso: 'patata',
  naso_grandezza: -60,
  bocca: 'larga',
  guance: 'si',
  lentiggini: 'si',
  vestito: 'giacca_college',
  scarpe: 'corsa',
}

// Cosa fa ognuno durante la sessione, e tra quali secondi
interface Compagno {
  nome: string
  avatar: Avatar
  fa: 'saluta' | 'spiega' | 'mano'
  da: number
  a: number
}

const COMPAGNI: Compagno[] = [
  {
    nome: 'Theo',
    avatar: {
      pelle: 'chiara',
      capelli: 'ciuffo',
      colore_capelli: 'rame',
      maglia: '#6C8468',
      pantaloni: '#33363D',
      viso: 'occhiali_tondi',
      occhi: 'puntini',
      occhi_grandezza: 80,
      colore_occhi: 'verdi',
      sopracciglia: 'folte',
      naso_grandezza: 40,
      bocca: 'storta',
      forma_viso: 'lungo',
      lentiggini: 'si',
      vestito: 'maglione',
      altezza: 90,
      larghezza: -90,
    },
    fa: 'saluta',
    da: 1,
    a: 4,
  },
  {
    nome: 'Amira',
    avatar: {
      pelle: 'olivastra',
      capelli: 'velo',
      colore_capelli: '#C78C84',
      maglia: '#4B6A8A',
      pantaloni: '#7A4E57',
      occhi: 'dolci',
      occhi_grandezza: 60,
      colore_occhi: 'grigi',
      sopracciglia_altezza: 60,
      naso: 'puntino',
      bocca: 'piccola',
      forma_viso: 'ovale',
      guance: 'si',
      vestito: 'cardigan_e_gonna',
      scarpe: 'stivaletto',
      colore_scarpe: '#33363D',
      altezza: -80,
      larghezza: -25,
    },
    fa: 'mano',
    da: 5,
    a: 9,
  },
  {
    nome: 'Jordan',
    avatar: {
      pelle: 'scura',
      capelli: 'rasati',
      colore_capelli: 'nero',
      maglia: '#B8573C',
      pantaloni: '#3F5573',
      testa: 'cuffie',
      occhi: 'calmi',
      occhi_distanza: 30,
      sopracciglia: 'dritte',
      naso: 'largo',
      forma_viso: 'largo',
      barba: 'corta',
      vestito: 'maglietta',
      scarpe: 'corsa',
      colore_scarpe: '#D3A24C',
      altezza: 55,
      larghezza: 85,
    },
    fa: 'spiega',
    da: 7,
    a: 12,
  },
  {
    nome: 'Priya',
    avatar: {
      pelle: 'bruna',
      capelli: 'lunghi',
      colore_capelli: 'nero',
      maglia: '#D3A24C',
      occhi: 'mandorla',
      occhi_distanza: 45,
      sopracciglia_altezza: 50,
      naso: 'insu',
      bocca: 'larga',
      forma_viso: 'ovale',
      nei: 'labbro',
      vestito: 'camicia_aperta',
      colore_scarpe: '#8E3B32',
      altezza: 45,
      larghezza: -70,
    },
    fa: 'saluta',
    da: 11,
    a: 14,
  },
]

// Dove sta ognuno, da sinistra: su uno schermo largo in fila, su uno stretto in posa come in una foto di classe.
// In posa chi saluta e chi alza la mano si muovono verso il centro: dall'altra parte uscirebbero dal bordo.
// Sporgendosi Theo arriva a 86 cm dal suo posto e Amira a 75: ai lati ci devono stare
interface Posto {
  nome: string
  x: number
  dietro: boolean
}

const IN_FILA: Posto[] = [
  { nome: 'Theo', x: -2.35, dietro: false },
  { nome: 'Amira', x: -1.2, dietro: false },
  { nome: 'You', x: 0, dietro: false },
  { nome: 'Jordan', x: 1.2, dietro: false },
  { nome: 'Priya', x: 2.4, dietro: false },
]
const IN_POSA: Posto[] = [
  { nome: 'Amira', x: -1.08, dietro: false },
  { nome: 'You', x: 0, dietro: false },
  { nome: 'Theo', x: 1, dietro: false },
  { nome: 'Jordan', x: -0.62, dietro: true },
  { nome: 'Priya', x: 0.62, dietro: true },
]

type Fase = 'prima' | 'studia' | 'finita'

export default function Demo() {
  const [fase, setFase] = useState<Fase>('prima')
  const [passati, setPassati] = useState(0) // secondi di sessione
  const [monete, setMonete] = useState(0)
  const [comprato, setComprato] = useState('') // id dell'oggetto
  const [festa, setFesta] = useState(false)
  const inPosa = useStretto()
  const calma = useCalma()
  const passo = useRef<HTMLElement>(null)

  useEffect(() => {
    document.title = 'Demo · Besidely'
    svegliaServer().catch(() => {}) // così è pronto se poi ci si iscrive
  }, [])

  useEffect(() => {
    if (fase !== 'studia') {
      return
    }
    const inizio = Date.now()
    const orologio = setInterval(() => {
      const secondi = (Date.now() - inizio) / 1000
      setPassati(secondi)
      if (secondi >= DURATA) {
        setFase('finita')
        setMonete(MONETE)
        setFesta(true)
      }
    }, 200)
    return () => clearInterval(orologio)
  }, [fase])

  useEffect(() => {
    if (!festa) {
      return
    }
    const fine = setTimeout(() => {
      setFesta(false)
      // i cappelli da comprare potrebbero essere più giù dello schermo. Chi sta già leggendo altro resta dov'è
      if (comprato === '' && window.scrollY === 0) {
        passo.current?.scrollIntoView({ block: 'nearest', behavior: calma ? 'instant' : 'smooth' })
      }
    }, FESTA)
    return () => clearTimeout(fine)
  }, [festa, comprato, calma])

  function comincia() {
    setFase('studia')
    // col telefono girato il pulsante sta sotto ai personaggi: si torna su a vederli studiare
    window.scrollTo({ top: 0, behavior: calma ? 'instant' : 'smooth' })
  }

  function compra(id: string, prezzo: number) {
    setMonete(monete - prezzo)
    setComprato(id)
    setFesta(true)
    // sul telefono i cappelli stanno sotto ai personaggi: si torna su a vedersi con quello nuovo in testa
    window.scrollTo({ top: 0, behavior: calma ? 'instant' : 'smooth' })
  }

  const persone: InClasse[] = []
  for (const posto of inPosa ? IN_POSA : IN_FILA) {
    const compagno = COMPAGNI.find((altro) => altro.nome === posto.nome)
    const persona: InClasse = { ...posto, avatar: IO, seduto: fase !== 'finita' }
    if (compagno === undefined && comprato !== '') {
      persona.avatar = { ...IO, testa: comprato }
    }
    if (compagno !== undefined) {
      persona.avatar = compagno.avatar
      const tocca = fase === 'studia' && passati >= compagno.da && passati < compagno.a
      if (tocca && compagno.fa === 'mano') {
        persona.mano = true
      }
      if (tocca && compagno.fa !== 'mano') {
        persona.gesto = compagno.fa
      }
    }
    if (festa) {
      persona.gesto = 'festeggia'
    }
    persone.push(persona)
  }

  return (
    <div className="scena palco demo" data-luogo="lofi">
      <Panorama luogo="lofi" />
      <header className="testata">
        <p className="insegna marchio">
          Besidely <span className="bandierina">Demo</span>
        </p>
        <Link className="bottone sole" to="/join">
          Create account
        </Link>
      </header>

      <main>
        <section className="aula-demo" aria-label="Study room">
          <div className="personaggi">
            <img
              className="ferma"
              src={inPosa ? '/scene/classe-stretta.webp' : '/scene/classe.webp'}
              alt=""
            />
            <Riparo>
              <Suspense fallback={null}>
                <Classe persone={persone} largo={inPosa ? 3.8 : 6.6} alto={inPosa ? 2.75 : 2.2} />
              </Suspense>
            </Riparo>
          </div>
          {persone.map((persona) => (
            <span
              key={persona.nome}
              className={persona.dietro ? 'targhetta dietro' : 'targhetta'}
              style={{ '--x': persona.x } as React.CSSProperties}
            >
              {persona.nome}
            </span>
          ))}
          {fase === 'studia' && <Orologio mancano={DURATA - passati} />}
          {fase === 'finita' && (
            <p className="tabellone">
              <Fiamma
                streak={1}
                settimana={{ fatti: 1, obiettivo: 3, obiettivo_prossimo: 3, salva_streak: 4, libera: false }}
                alta={56}
              />
              <Monete quante={monete} />
            </p>
          )}
        </section>

        <section className="passo" aria-live="polite" ref={passo}>
          {fase === 'prima' && (
            <>
              <h1>Sit down and study for 15 seconds</h1>
              <p>
                Theo, Amira, Jordan and Priya are pretend classmates. In the app, those seats are for your
                friends.
              </p>
              <div className="fila">
                <button className="bottone sole" onClick={comincia}>
                  Start the session
                </button>
                <a className="link" href="#materials">
                  Skip to the AI examples
                </a>
              </div>
            </>
          )}
          {fase === 'studia' && (
            <>
              <h1>You're all studying</h1>
              <p>In the app you pick how long, and you can talk while you work.</p>
              {/* le foto dei cappelli in vendita si fanno adesso: alla fine ci sono già */}
              <div hidden>
                {IN_VENDITA.map((id) => (
                  <Ritratto key={id} soggetto={{ avatar: { ...IO, testa: id } }} nome="" />
                ))}
              </div>
            </>
          )}
          {fase === 'finita' && comprato === '' && <Negozietto monete={monete} compra={compra} />}
          {comprato !== '' && (
            <>
              <h1>It looks good on you</h1>
              <p>
                This page forgets everything when you close it. With an account you keep your streak, your
                coins and your look.
              </p>
              <div className="fila">
                <a className="bottone sole" href="#materials">
                  See the AI examples
                </a>
                <Link className="link" to="/join">
                  Create account
                </Link>
              </div>
            </>
          )}
        </section>

        <Esempi />
        <section className="banco">
          <h2>Your own room is waiting</h2>
          <p>It's free. Pick a place, invite a friend or study on your own.</p>
          <Link className="bottone sole" to="/join">
            Create account
          </Link>
        </section>
      </main>
      <Fotografo />
    </div>
  )
}

function Orologio({ mancano }: { mancano: number }) {
  const secondi = Math.max(0, Math.ceil(mancano))
  return (
    <p className="tabellone" role="timer" aria-label={secondi + ' seconds left'}>
      <span className="cifre">0:{String(secondi).padStart(2, '0')}</span>
      <progress max={DURATA} value={DURATA - mancano} aria-hidden="true" />
    </p>
  )
}

function Negozietto(props: { monete: number; compra: (id: string, prezzo: number) => void }) {
  return (
    <>
      <h1>Day 1 of your streak</h1>
      <p>
        You earned {MONETE.toLocaleString('en-US')} coins, enough for your first hat. In the app you earn some
        for every minute you study.
      </p>
      <ul className="vetrina">
        {catalogo
          .filter((oggetto) => IN_VENDITA.includes(oggetto.id))
          .map((oggetto) => (
            <li key={oggetto.id}>
              <Ritratto soggetto={{ avatar: { ...IO, testa: oggetto.id } }} nome={oggetto.nome} />
              <div>
                <strong>{oggetto.nome}</strong>
                <button
                  className="bottone sole piccolo"
                  onClick={() => props.compra(oggetto.id, oggetto.prezzo!)}
                >
                  <span className="nascosto">Buy {oggetto.nome} for </span>
                  <span className="monete">{oggetto.prezzo!.toLocaleString('en-US')}</span>
                </button>
              </div>
            </li>
          ))}
      </ul>
    </>
  )
}

// ---------- Gli esempi dell'AI ----------

interface EsempiPronti {
  titolo: string
  creato: string
  domanda: RispostaDocumento & { domanda: string }
  mappa: Mappa
  schema: Schema
  flashcard: Flashcard
  quiz: Quiz
}

const VOCI = [
  { valore: 'domanda', testo: 'Ask a question' },
  { valore: 'mappa', testo: 'Concept map' },
  { valore: 'schema', testo: 'Outline' },
  { valore: 'flashcard', testo: 'Flashcards' },
  { valore: 'quiz', testo: 'Quiz' },
]

function apriPagina(pagina: number) {
  window.open(PDF + '#page=' + pagina, '_blank', 'noopener')
}

function Esempi() {
  const [esempi, setEsempi] = useState<EsempiPronti | null>(null)
  const [errore, setErrore] = useState(false)
  const [quale, setQuale] = useState('domanda')
  const [preferenze, setPreferenze] = useState(INIZIALI) // qui non c'è un account dove salvarle
  useLayoutEffect(() => applicaPreferenze(preferenze), [preferenze])

  function preferisci(modifica: Partial<Preferenze>) {
    setPreferenze({ ...preferenze, ...modifica })
  }

  useEffect(() => {
    async function carica() {
      try {
        const risposta = await fetch('/esempio/esempi.json')
        setEsempi(await risposta.json())
      } catch {
        setErrore(true)
      }
    }
    carica()
  }, [])

  return (
    <ContestoPreferenze value={{ preferenze, preferisci, errore: '' }}>
      <section className="banco" id="materials">
        <h2>One PDF in, a whole study kit out</h2>
        <p>
          The app's AI made all of this from <a href={PDF}>a 10-page reading on Camus</a>. We saved the
          results here, so looking at them sends nothing anywhere. In the app you use your own PDFs, with a
          small weekly limit because Besidely runs on free AI.
        </p>
        {errore && <p role="alert">The examples didn't load. Reload the page to try again.</p>}
        {esempi !== null && (
          <>
            <Scelta titolo="What to look at" nome="esempio" voci={VOCI} scelto={quale} cambia={setQuale} />
            <div className="esempio">
              <AreaLettura titolo={VOCI.find((voce) => voce.valore === quale)!.testo}>
                {quale === 'domanda' && (
                  <Risposta domanda={esempi.domanda.domanda} risposta={esempi.domanda} apri={apriPagina} />
                )}
                {quale === 'mappa' && <MappaConcettuale mappa={esempi.mappa} apri={apriPagina} />}
                {quale === 'schema' && <SchemaPunti schema={esempi.schema} apri={apriPagina} />}
                {quale === 'flashcard' && <Mazzetto flashcard={esempi.flashcard} apri={apriPagina} />}
                {quale === 'quiz' && <QuizDaFare quiz={esempi.quiz} apri={apriPagina} />}
              </AreaLettura>
            </div>
            <p className="fonte">
              The reading is adapted from Wikipedia and available under{' '}
              <a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>. Its last page lists
              the articles.
            </p>
          </>
        )}
      </section>
      {/* solo dopo gli esempi: se c'è già, quando arrivano la spingono giù fuori dallo schermo */}
      {(esempi !== null || errore) && <ProvaTua voci={VOCI} />}
    </ContestoPreferenze>
  )
}

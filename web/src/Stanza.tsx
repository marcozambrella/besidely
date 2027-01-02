// La schermata di studio: tutto quello che si può fare dentro una stanza, da tastiera e dal telefono.
// I dati e i comandi arrivano da useStanza e useSessione (stanza.ts): qui si decide solo cosa mostrare e a chi.
import { Component, lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type {
  ChangeEvent,
  FocusEvent,
  FormEvent,
  KeyboardEvent,
  MouseEvent,
  ReactNode,
  RefObject,
} from 'react'
import { Canvas, type RootState } from '@react-three/fiber'
import {
  apriMazzo,
  chiediAmiciziaQui,
  ErroreServer,
  FOGLIO_SCHERMO,
  invitaInStanza,
  leggiAmici,
  leggiDocumenti,
  leggiEsami,
  leggiGruppi,
  leggiMateriali,
  leggiMazzi,
  leggiProgressi,
  leggiRichiesteAmicizia,
  leggiStanza,
  MASSIMO_FOGLI,
  votaCarta,
} from './api.ts'
import type {
  Avatar,
  Documento,
  Esame,
  EsitoSessione,
  GiocoCarte,
  GiocoQuiz,
  GiocoSpiega,
  ImpostazioniStanza,
  Mascotte,
  Mazzo,
  Modalita,
  Permesso,
  PersonaStanza,
  RiassuntoStanza,
  StatoStanza,
} from './api.ts'
import type { Gesto, InMano, ProprietaAvatar } from './Avatar3D.tsx'
import { finezza, RIMESSA, RIPOSATO, SENZA_SCENA, useGradino } from './fatica.ts'
import type { Fatica } from './fatica.ts'
import Lavagna from './Lavagna.tsx'
import { Respiro } from './Respiro.tsx'
import { useTrattieni } from './ritorno.ts'
import { useLavagna } from './lavagna3d.ts'
import { Luogo3D } from './Luogo3D.tsx'
import type { InScena, Libero, SidAccanto } from './Luogo3D.tsx'
import { Icona, Riparo } from './Pezzi.tsx'
import { Ritratto } from './Ritratto.tsx'
import { suona } from './chiamate.ts'
import { TONO_VIVIDO } from './colore.ts'
import { useUtente } from './contesto.ts'
import { NOMI_MODALITA } from './modalita.ts'
import { NOMI_BRANI, useMusica, useSuoni } from './musica.ts'
import type { Brano } from './musica.ts'
import { nomiOggetti } from './oggetti.ts'
import {
  leggiFoto,
  rimpicciolisci,
  secondiPassati,
  secondiRimasti,
  useSessione,
  useStanza,
} from './stanza.ts'
import type { Reazione, StanzaAperta } from './stanza.ts'
import { usePreferenze } from './preferenze.ts'
import { usePiccolo } from './schermo.ts'
import { sidDi } from './sid.ts'
import './Lettura.css'
import './Stanza.css'

const NoteStanza = lazy(() => import('./NoteStanza.tsx')) // con il lettore di PDF, che pesa

type Sessione = ReturnType<typeof useSessione>
type Musica = ReturnType<typeof useMusica>
type Suoni = ReturnType<typeof useSuoni>

const POSTI = 6
const DURATA_AVVISO = 7000 // millisecondi
const FESTA_DI_SID = 4000
const PAUSA_CI_SEI = 60_000 // il suono di "Still here?" si ripete: chi studia su carta può non sentire il primo
const MINUTI_GIORNATA = 10 // in tutto, in una giornata: lo decide il server, qui si scrive soltanto
const MASSIMO_DOMANDE = 50 // quante domande, o carte, accetta il server
const LATO_SFONDO = 1600 // pixel
const VOLUME_VOCE = 0.02 // da qui in su qualcuno sta parlando, e non è solo il rumore della stanza
const CARATTERI_SFONDO = 400_000 // il limite del server

const NOTE_CI_SEI = [659, 880] // hertz

// il tasto indietro del browser chiede questo, invece di buttare fuori
const USCITA = {
  titolo: 'Leave the room?',
  testo: 'Your session ends here. The time you studied counts.',
  resta: 'Stay',
  esci: 'Leave room',
}

const ICONE = {
  esci: 'M14 4H5v16h9M10 12h11M17 8l4 4-4 4',
  chiudi: 'M6 6l12 12M18 6L6 18',
  avvia: 'M7 4.5v15l12-7.5z',
  pausa: 'M8 5v14M16 5v14',
  avanti: 'M5 5v14l10-7zM19 5v14',
  piu: 'M12 4v16M4 12h16',
  microfono: 'M12 3a3 3 0 0 1 3 3v5a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21',
  muto: 'M9 6a3 3 0 0 1 6 0v4.5M9 9.5V11a3 3 0 0 0 4.5 2.6M5.5 11a6.5 6.5 0 0 0 10.4 5.2M12 17.5V21M4 3l16 18',
  chiama:
    'M5 4h4l1.5 4.5-2.3 1.8a13 13 0 0 0 5.5 5.5l1.8-2.3L20 15v4a1.6 1.6 0 0 1-1.7 1.6A16 16 0 0 1 3.4 5.7 1.6 1.6 0 0 1 5 4',
  riaggancia: 'M3 15.5v-2.2c5-5 13-5 18 0v2.2l-4.5 1-1-3.2c-2.3-.7-4.7-.7-7 0l-1 3.2z',
  mano:
    'M7.5 13V6a1.5 1.5 0 0 1 3 0v5M10.5 11V4.5a1.5 1.5 0 0 1 3 0V11M13.5 11V6a1.5 1.5 0 0 1 3 0v6' +
    'M16.5 12V9.5a1.5 1.5 0 0 1 3 0V15a6 6 0 0 1-6 6h-1c-2 0-3.5-.8-4.6-2.5L4.3 14a1.5 1.5 0 0 1 2.5-1.6L7.5 13',
  reagisci: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18M8.3 14a4.3 4.3 0 0 0 7.4 0M9 9.5v.1M15 9.5v.1',
  mostra: 'M3.5 4h17v10h-17zM12 14v7M8 9h8',
  musica: 'M9 17.5V5l11-2v12.5M9 17.5a3 3 0 1 1-6 0 3 3 0 0 1 6 0M20 15.5a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
}

const FRASI_MODALITA: Record<Modalita, string> = {
  sprint: 'One short push, everyone together.',
  pomodoro: 'Focus, break, repeat.',
  flow: 'No countdown. Stop when you are done.',
  quiz_round: 'One question each, the others answer quietly.',
  teach_it: 'Take turns explaining a topic to the others.',
  flashcard_review: 'Think, flip, rate how well you knew it.',
  team_battle: 'Two teams, same questions.',
  exam_sim: 'Real sections, real timing.',
  libera: 'No timer, no game. Talk, draw, study your own way.',
}

// nome della reazione, come viaggia in rete -> cosa si legge e cosa fa l'avatar
const REAZIONI: Record<string, { testo: string; gesto: Gesto | null }> = {
  capito: { testo: 'Got it!', gesto: 'festeggia' },
  perso: { testo: "I'm lost", gesto: null },
  bravo: { testo: 'Nice one!', gesto: 'festeggia' },
  ripeti: { testo: 'Say that again?', gesto: null },
  ciao: { testo: 'Hi!', gesto: 'saluta' },
}

const NOMI_PERMESSI: Record<Permesso, string> = {
  lavagna: 'write on the board',
  schermo: 'share their screen',
  scrivi_su_schermo: 'write on your screen',
}

// ---------- Piccole cose usate da più pezzi ----------

function spiegaErrore(guasto: unknown): string {
  if (guasto instanceof ErroreServer) {
    return guasto.messaggio
  }
  const nome = guasto instanceof Error ? guasto.name : ''
  if (nome === 'NotAllowedError') {
    return 'It was cancelled, or your browser blocked it. You can allow it next to the address bar.'
  }
  if (nome === 'NotFoundError') {
    return "We can't find a camera or microphone on this device."
  }
  if (nome === 'NotSupportedError' || nome === 'EncodingError' || nome === 'InvalidStateError') {
    return "This file can't be opened here. Try another one."
  }
  return 'Something went wrong. Please try again.'
}

function orologio(secondi: number): string {
  const interi = Math.ceil(secondi)
  const ore = Math.floor(interi / 3600)
  const minuti = Math.floor((interi % 3600) / 60)
  const resto = String(interi % 60).padStart(2, '0')
  if (ore > 0) {
    return ore + ':' + String(minuti).padStart(2, '0') + ':' + resto
  }
  return minuti + ':' + resto
}

function trovaPersona(stato: StatoStanza, id: string | null): PersonaStanza | null {
  for (const persona of stato.persone) {
    if (persona.id === id) {
      return persona
    }
  }
  return null
}

function nomeDi(stato: StatoStanza, id: string | null): string {
  const persona = trovaPersona(stato, id)
  return persona === null ? 'Someone' : persona.soprannome
}

function staFerma(stato: StatoStanza): boolean {
  return stato.timer.fase === 'attesa' || stato.timer.fase === 'fine'
}

/** Ridisegna chi la usa una volta al secondo: serve a chi mostra il tempo che passa. */
function useSecondi() {
  const [, setGiro] = useState(0)
  useEffect(() => {
    const battito = setInterval(() => setGiro((giro) => giro + 1), 1000)
    return () => clearInterval(battito)
  }, [])
}

interface Voce<Valore> {
  valore: Valore
  nome: string
}

/** Pulsanti tra cui uno solo è scelto: le viste della stanza e i pannelli di lato. null = nessuno, è tutto chiuso. */
function Scelte<Valore extends string>(proprieta: {
  titolo: string
  voci: Voce<Valore>[]
  scelta: Valore | null
  suScelta: (valore: Valore) => void
  children?: ReactNode
}) {
  return (
    <div className="stanza-scelte" role="group" aria-label={proprieta.titolo}>
      {proprieta.voci.map((voce) => (
        <button
          key={voce.valore}
          type="button"
          aria-pressed={voce.valore === proprieta.scelta}
          onClick={() => proprieta.suScelta(voce.valore)}
        >
          {voce.nome}
        </button>
      ))}
      {proprieta.children}
    </div>
  )
}

/** Un file dal computer o dalla galleria del telefono, che si apre anche con la tastiera. */
function SceltaFile(proprieta: { nome: string; tipi: string; suFile: (file: File) => void }) {
  function suCambio(evento: ChangeEvent<HTMLInputElement>) {
    const file = evento.target.files![0]
    if (file !== undefined) {
      proprieta.suFile(file)
    }
    evento.target.value = '' // così si può scegliere di nuovo lo stesso
  }
  return (
    <label className="bottone chiaro stanza-file">
      {proprieta.nome}
      <input type="file" accept={proprieta.tipi} onChange={suCambio} />
    </label>
  )
}

// ---------- Prima di entrare ----------

/** Quello che si vede da fuori: la stanza con chi c'è già dentro, e un cartellino di fianco. */
function Porta({ luogo, dentro, children }: { luogo: string; dentro: Avatar[]; children: ReactNode }) {
  const riquadro = useRef<HTMLDivElement>(null)
  const niente = useRef(null)
  const libero = useLibero(riquadro)
  const [ferma, setFerma] = useState(false)
  const [fatica, setFatica] = useState(RIPOSATO)
  const persone: InScena[] = []
  for (const avatar of dentro) {
    persone.push({ chi: String(persone.length), avatar })
  }
  return (
    <div className="stanza stanza-porta" data-luogo={luogo}>
      <div className="stanza-luogo" aria-hidden="true">
        <Tela
          luogo={luogo}
          libero={libero}
          ferma={ferma}
          suFerma={setFerma}
          fatica={fatica}
          suFatica={setFatica}
        >
          {(libero) => (
            <Luogo3D
              quale={luogo}
              stanza="porta"
              io=""
              scarto={0}
              persone={persone}
              segnati={[]}
              scritte={niente}
              libero={libero}
              spiega={null}
              lavagna={null}
              schermo={null}
              oggetti={[]}
            />
          )}
        </Tela>
      </div>
      <div className="stanza-tela" ref={riquadro} />
      <main className="cartellino">{children}</main>
    </div>
  )
}

const LUOGO_ATTESA = 'lofi' // finché non si sa quale luogo è

/** Chi c'è e cosa si fa, prima di entrare con un codice. */
export function Ingresso(proprieta: { codice: string; suEntra: () => void; suAnnulla: () => void }) {
  const { codice, suEntra, suAnnulla } = proprieta
  const [letta, setLetta] = useState<{ chiesto: string; riassunto: RiassuntoStanza } | null>(null)
  const [errore, setErrore] = useState('')

  useEffect(() => {
    let attuale = true
    leggiStanza(codice)
      .then((riassunto) => attuale && setLetta({ chiesto: codice, riassunto }))
      .catch((guasto) => attuale && setErrore(spiegaErrore(guasto)))
    return () => {
      attuale = false
    }
  }, [codice])

  // con un codice nuovo, finché non arriva la risposta, qui c'è ancora la stanza di prima. Si confronta il codice
  // chiesto e non quello della stanza: chi scrive "otter 4821" trova OTTER-4821
  if (letta === null || letta.chiesto !== codice) {
    return (
      <Porta luogo={LUOGO_ATTESA} dentro={[]}>
        <p role="status">{errore === '' ? 'Looking for the room…' : errore}</p>
        <button type="button" className="bottone chiaro" onClick={suAnnulla}>
          Back
        </button>
      </Porta>
    )
  }

  const { riassunto } = letta
  const nomi = []
  const avatar = []
  for (const persona of riassunto.persone) {
    nomi.push(persona.soprannome)
    avatar.push(persona.avatar)
  }
  return (
    <Porta luogo={riassunto.luogo} dentro={avatar}>
      <h1>{riassunto.nome}</h1>
      <p>
        {NOMI_MODALITA[riassunto.modalita]}. {FRASI_MODALITA[riassunto.modalita]}
      </p>
      <p>{nomi.length === 0 ? 'Nobody is inside right now.' : 'Inside: ' + nomi.join(', ')}</p>
      {riassunto.posti_liberi === 0 && <p>This room is full.</p>}
      <div className="fila">
        <button
          type="button"
          className="bottone sole"
          autoFocus
          disabled={riassunto.posti_liberi === 0}
          onClick={suEntra}
        >
          Join room
        </button>
        <button type="button" className="bottone chiaro" onClick={suAnnulla}>
          Not now
        </button>
      </div>
    </Porta>
  )
}

// ---------- La stanza ----------

type Palco = 'luogo' | 'lavagna' | 'note' | 'schermo'
type Pannello = 'persone' | 'chat' | 'studio' | 'chiama'
type Cassetto = 'mostra' | 'reagisci' | 'musica'

/** Quello che serve a quasi tutti i pezzi della schermata. */
interface Comune {
  stanza: StanzaAperta
  stato: StatoStanza
  io: string // id di chi usa questo sito
  ioPersona: PersonaStanza
}

type Prova = (azione: () => Promise<unknown>) => void

/** Quello che serve alla pagina di fine sessione. */
export interface Uscita {
  esito: EsitoSessione
  luogo: string
  idAula: string | null
  persone: PersonaStanza[] // prima chi c'è ancora, poi chi se n'è già andato da solo
}

interface ProprietaStanza {
  codice: string
  io: string
  idCorso?: string // la materia che sta studiando: è di ciascuno, non della stanza
  subitoInVoce?: boolean // chi risponde a una chiamata vuole già parlare
  chiama?: string[] // id di chi far squillare appena entrati: da fuori il server non lo permette
  suUscita: (uscita: Uscita | null) => void // null se non c'è niente da raccontare
}

/** Sul telefono si parte chiusi: la stanza riempie lo schermo, e persone e invito sono a un tocco. */
function pannelloDiPartenza(piccolo: boolean, chiama: string[]): Pannello | null {
  if (piccolo) {
    return null
  }
  return chiama.length > 0 ? 'chiama' : 'persone'
}

export default function Stanza(proprieta: ProprietaStanza) {
  const { codice, io, idCorso, subitoInVoce = false, chiama = [], suUscita } = proprieta
  const stanza = useStanza(codice, io)
  const sessione = useSessione(stanza, idCorso)
  const sid = useMioSid(sessione)
  const [palco, setPalco] = useState<Palco>('luogo')
  const [noteAperte, setNoteAperte] = useState(false) // dalla prima volta restano lì nascoste: si ritrova la pagina
  const piccolo = usePiccolo()
  const [pannello, setPannello] = useState<Pannello | null>(() => pannelloDiPartenza(piccolo, chiama))
  const [cassetto, setCassetto] = useState<Cassetto | null>(null)
  const [problema, setProblema] = useState('')
  const [chatLetta, setChatLetta] = useState(0)
  const [esco, setEsco] = useState(false)
  const [schermoVisto, setSchermoVisto] = useState<string | null>(null)
  const [posti, setPosti] = useState<(string | null)[]>(new Array(POSTI).fill(null)) // chi siede dove
  const [fatica, setFatica] = useState(RIPOSATO) // qui e non in Scena: passando alla lavagna e tornando resta com'è
  const giaInVoce = useRef(false)
  const giaChiamati = useRef(false)
  const passati = useRef<Record<string, PersonaStanza>>({}) // chi c'è stato, anche se è uscito prima di me
  const { stato, chiamata, ioPersona, schermoDi, collegamento } = stanza
  // mandati via, o con la stanza aperta in un'altra scheda, `stato` resta pieno: qui però non si sente più niente
  let luogoDeiSuoni: string | null = null
  if (stato !== null && collegamento !== 'rifiutato') {
    luogoDeiSuoni = stato.luogo
  }
  const musica = useMusica(qualcunoParla, luogoDeiSuoni !== null)
  const suoni = useSuoni(luogoDeiSuoni, qualcunoParla, chiamata?.stato === 'accesa')

  // Uno schermo condiviso si apre da solo per chi guarda, e quando finisce si torna al luogo
  if (schermoDi !== schermoVisto) {
    setSchermoVisto(schermoDi)
    if (schermoDi !== null && schermoDi !== io) {
      apriVista('schermo')
    }
    if (schermoDi === null && palco === 'schermo') {
      setPalco('luogo')
    }
  }

  useEffect(() => {
    if (subitoInVoce && !giaInVoce.current && collegamento === 'collegato' && chiamata!.stato === 'spenta') {
      giaInVoce.current = true
      stanza.entraInVoce()
    }
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [subitoInVoce, collegamento])

  useEffect(() => {
    if (stato !== null) {
      for (const persona of stato.persone) {
        passati.current[persona.id] = persona
      }
    }
  }, [stato])

  /** Gli altri, non io: mentre parlo la mia musica la sento solo io. */
  function qualcunoParla(): boolean {
    if (stato === null || chiamata === null) {
      return false
    }
    for (const persona of stato.persone) {
      if (persona.id !== io && chiamata.volume(persona.id) > VOLUME_VOCE) {
        return true
      }
    }
    return false
  }

  useEffect(() => {
    if (chiama.length > 0 && !giaChiamati.current && collegamento === 'collegato') {
      giaChiamati.current = true
      prova(() => invitaInStanza(codice, chiama))
    }
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [collegamento])

  /**
   * Su uno schermo piccolo lavagna e pannello insieme non ci stanno: aprendo l'una si chiude l'altro.
   * Per leggere serve tutto il posto che c'è: aprendo gli appunti il pannello si chiude sempre.
   */
  function apriVista(nuova: Palco) {
    setPalco(nuova)
    if (nuova === 'note') {
      setNoteAperte(true)
    }
    if (nuova === 'note' || (piccolo && nuova !== 'luogo')) {
      apriPannello(null)
    }
  }

  function apriPannello(nuovo: Pannello | null) {
    if (pannello === 'chat') {
      setChatLetta(stanza.chat.length)
    }
    setPannello(nuovo)
  }

  function chiudiPannello(evento: MouseEvent<HTMLButtonElement>) {
    apriPannello(null)
    // questo pulsante sparisce: chi usa la tastiera riparte dalla prima linguetta
    evento.currentTarget.parentElement!.querySelector('button')!.focus()
  }

  /** Con la tastiera si arriva ad altro: il cassetto si chiude, se no coprirebbe quello che si raggiunge. */
  function cambiaFuoco(evento: FocusEvent<HTMLElement>) {
    if (evento.target.closest('.stanza-comandi') === null) {
      setCassetto(null)
    }
  }

  function tastoComandi(evento: KeyboardEvent<HTMLElement>) {
    if (evento.key === 'Escape' && cassetto !== null) {
      evento.currentTarget.querySelector<HTMLElement>('[aria-expanded="true"]')!.focus()
      setCassetto(null)
    }
  }

  /** Fa una cosa che può andare storta, e se succede lo dice. */
  async function prova(azione: () => Promise<unknown>) {
    setProblema('')
    try {
      await azione()
    } catch (guasto) {
      setProblema(spiegaErrore(guasto))
    }
  }

  async function esci() {
    setEsco(true)
    let esito = null
    try {
      esito = await sessione.concludi()
    } catch {
      // senza rete la sessione la chiude il server da solo, con i minuti fatti finora
    }
    if (esito === null) {
      esito = sessione.esito // le monete le aveva già prese dal pannello
    }
    if (esito === null || stato === null) {
      suUscita(null)
      return
    }
    const presenti = stato.persone.map((persona) => persona.id)
    // chi è stato mandato via non è né tra i presenti né tra gli usciti
    const usciti = Object.values(passati.current).filter(
      (persona) => stanza.usciti.includes(persona.id) && !presenti.includes(persona.id),
    )
    suUscita({ esito, luogo: stato.luogo, idAula: stato.id_aula, persone: [...stato.persone, ...usciti] })
  }

  /** La pagina di un PDF va su un foglio nuovo della lavagna, e da lì ci scrivono tutti. */
  async function mettiSullaLavagna(disegna: () => Promise<HTMLCanvasElement>) {
    if (stato!.fogli >= MASSIMO_FOGLI) {
      setProblema('The board is full: it holds ' + MASSIMO_FOGLI + ' pages at most.')
      return
    }
    await prova(async () => {
      const sfondo = rimpicciolisci(await disegna(), LATO_SFONDO, CARATTERI_SFONDO)
      if (stanza.invia('foglio', { foglio: stato!.fogli + 1, sfondo, tutti: true })) {
        apriVista('lavagna')
      }
    })
  }

  // con il tasto indietro non si perde la sessione per sbaglio: prima si chiede, poi si esce come con "Leave room"
  const ultimoEsci = useRef(esci)
  useEffect(() => {
    ultimoEsci.current = esci
  })
  const dentro = collegamento !== 'rifiutato' && stato !== null && !esco
  const domanda = useMemo(() => {
    if (!dentro) {
      return null
    }
    return { ...USCITA, suEsci: () => ultimoEsci.current() }
  }, [dentro])
  useTrattieni(domanda)

  if (collegamento === 'rifiutato' || stato === null || ioPersona === null || chiamata === null) {
    const fuori = collegamento === 'rifiutato'
    const motivo = stanza.avviso === null ? "You can't enter this room." : stanza.avviso.messaggio
    return (
      <Porta luogo={LUOGO_ATTESA} dentro={[]}>
        <p role="status">{fuori ? motivo : 'Joining the room… The first time it can take a minute.'}</p>
        <button type="button" className="bottone chiaro" onClick={esci}>
          Back
        </button>
      </Porta>
    )
  }

  const postiNuovi = assegnaPosti(posti, stato.persone)
  if (postiNuovi.join() !== posti.join()) {
    setPosti(postiNuovi)
  }

  const viste: Voce<Palco>[] = [
    { valore: 'luogo', nome: 'Room' },
    { valore: 'lavagna', nome: 'Board' },
    { valore: 'note', nome: 'Notes' },
  ]
  if (schermoDi !== null) {
    viste.push({ valore: 'schermo', nome: 'Screen' })
  }
  const daLeggere = pannello === 'chat' ? 0 : stanza.chat.length - chatLetta
  const pannelli: Voce<Pannello>[] = [
    { valore: 'persone', nome: 'People (' + stato.persone.length + ')' },
    { valore: 'chat', nome: daLeggere > 0 ? 'Chat (' + daLeggere + ' new)' : 'Chat' },
    { valore: 'studio', nome: 'Study' },
    { valore: 'chiama', nome: 'Invite' },
  ]
  const comune = { stanza, stato, io, ioPersona }
  const conVideo = chiamata.schermo !== null || Object.keys(chiamata.video).length > 0 // spegne i filtri di colore

  return (
    <div
      className="stanza"
      data-luogo={stato.luogo}
      data-lato={pannello === null ? 'chiuso' : 'aperto'}
      data-video={conVideo ? '' : undefined}
      onFocus={cambiaFuoco}
    >
      <header className="stanza-testata">
        <div className="insegna">
          <h1>{stato.nome}</h1>
          {stato.modalita === 'libera' && sessione.oggiVale === false && (
            <p>
              {sessione.minutiOggi} of {MINUTI_GIORNATA} min for your streak
            </p>
          )}
        </div>
        {stato.modalita !== 'libera' && (
          <div className="stanza-tempo">
            <Orologio stato={stato} scarto={stanza.scarto} />
            <ComandiTimer {...comune} />
          </div>
        )}
        <Scelte titolo="View" voci={viste} scelta={palco} suScelta={apriVista} />
        <button type="button" className="bottone chiaro stanza-esci" disabled={esco} onClick={esci}>
          <Icona disegno={ICONE.esci} />
          <span>Leave room</span>
        </button>
      </header>

      <Avvisi
        {...comune}
        sessione={sessione}
        suoni={suoni}
        allaLavagna={palco === 'lavagna'}
        problema={problema}
        suChiudi={() => setProblema('')}
      />

      <main>
        <section className="stanza-palco" aria-label="View">
          {palco === 'luogo' && (
            <Scena
              {...comune}
              posti={posti}
              suInvita={() => apriPannello('chiama')}
              fatica={fatica}
              suFatica={setFatica}
              sid={sid}
            />
          )}
          {(palco === 'lavagna' || palco === 'schermo') && (
            <Foglio {...comune} suSchermo={palco === 'schermo'} prova={prova} />
          )}
          {noteAperte && (
            <div className="stanza-note" hidden={palco !== 'note'}>
              <Riparo invece={<NoteRotte />}>
                <Suspense fallback={<NoteInArrivo />}>
                  <NoteStanza
                    idAula={stato.id_aula}
                    conPannello={pannello !== null}
                    suLavagna={puoVoltare(stato, ioPersona) ? mettiSullaLavagna : undefined}
                  />
                </Suspense>
              </Riparo>
            </div>
          )}
        </section>

        <section className="stanza-lato" aria-label="Panel">
          <Scelte titolo="Panel" voci={pannelli} scelta={pannello} suScelta={apriPannello}>
            {pannello !== null && (
              <button type="button" aria-label="Close panel" onClick={chiudiPannello}>
                <Icona disegno={ICONE.chiudi} />
              </button>
            )}
          </Scelte>
          {pannello !== null && (
            <div className="cartellino stanza-pannello">
              {pannello === 'persone' && <Persone {...comune} prova={prova} />}
              {pannello === 'chat' && <Chat {...comune} />}
              {pannello === 'studio' && <Studio {...comune} sessione={sessione} prova={prova} />}
              {pannello === 'chiama' && <Chiama {...comune} prova={prova} />}
            </div>
          )}
        </section>
      </main>

      <footer className="stanza-comandi" onKeyDown={tastoComandi}>
        <Comandi {...comune} cassetto={cassetto} suCassetto={setCassetto} prova={prova} />
        {cassetto !== null && (
          <div className="cartellino stanza-cassetto">
            {cassetto === 'reagisci' && <Reazioni stanza={stanza} />}
            {cassetto === 'mostra' && <Mostra {...comune} prova={prova} suFatto={() => setCassetto(null)} />}
            {cassetto === 'musica' && <SceltaMusica musica={musica} suoni={suoni} prova={prova} />}
          </div>
        )}
      </footer>

      {(ioPersona.rispondi_entro !== null || ioPersona.assente) && (
        <AncoraQui
          entro={ioPersona.rispondi_entro}
          inChiamata={chiamata.stato === 'accesa'}
          scarto={stanza.scarto}
          suRisposta={() => stanza.invia('ci_sono', {})}
        />
      )}
    </div>
  )
}

// ---------- Tempo e avvisi ----------

function Orologio({ stato, scarto }: { stato: StatoStanza; scarto: number }) {
  useSecondi()
  const { timer } = stato
  let tempo = ''
  if (!staFerma(stato)) {
    // senza una fine, come in Flow, si conta in avanti
    tempo = orologio(secondiRimasti(timer, scarto) ?? secondiPassati(timer, scarto))
  }
  let titolo = timer.titolo
  if (timer.giri > 1 && tempo !== '') {
    titolo = titolo + ', ' + timer.giro + ' of ' + timer.giri
  }
  return (
    <p className="stanza-orologio">
      <span>{titolo}</span> <strong>{tempo}</strong> {timer.in_pausa && <span>Paused</span>}
    </p>
  )
}

/** La giornata ha cominciato a valere mentre eravamo qui. A mezzanotte ne comincia un'altra, con il suo avviso. */
function useGiornataValida({ oggiVale }: Sessione): boolean {
  const [mancava, setMancava] = useState(false) // se no valeva già da prima
  if (!mancava && oggiVale === false) {
    setMancava(true)
  }
  return mancava && oggiVale === true
}

/** Il mio Sid, che legge accanto a me. Quando la giornata vale si rilegge com'è: si sveglia o riprende colore, e fa festa. */
function useMioSid(sessione: Sessione): SidAccanto | undefined {
  const { utente } = useUtente()
  const giornataValida = useGiornataValida(sessione)
  const [mascotte, setMascotte] = useState<Mascotte | null>(null)
  const [festeggia, setFesteggia] = useState(false)

  useEffect(() => {
    leggiProgressi()
      .then((progressi) => {
        setMascotte(progressi.mascotte)
        setFesteggia(giornataValida)
      })
      .catch(() => {}) // senza rete Sid non c'è, e il resto funziona lo stesso
  }, [giornataValida])

  useEffect(() => {
    if (festeggia) {
      const fine = setTimeout(() => setFesteggia(false), FESTA_DI_SID)
      return () => clearTimeout(fine)
    }
  }, [festeggia])

  if (mascotte === null) {
    return undefined
  }
  return { ...sidDi(mascotte, utente.sid), gesto: festeggia ? 'festeggia' : null }
}

/** L'ultimo oggetto arrivato nella stanza da quando siamo qui. */
function useOggettoNuovo(stato: StatoStanza): string | null {
  const [visti, setVisti] = useState<string[] | null>(null)
  const [nuovo, setNuovo] = useState<string | null>(null)
  const oggetti = stato.stanza_mese === null ? null : stato.stanza_mese.oggetti
  if (oggetti !== null && (visti === null || oggetti.join() !== visti.join())) {
    setVisti(oggetti)
    // gli stessi di prima più uno: se è entrato qualcuno, invece, la stanza è un'altra e cambiano tutti
    if (visti !== null && oggetti.slice(0, -1).join() === visti.join()) {
      setNuovo(oggetti[oggetti.length - 1])
    }
  }
  return nuovo
}

/** Quante pagine sono arrivate sulla lavagna mentre si guardava altro: chi non lo sa non va a scriverci. */
function usePagineNuove(sfondo: string | null, allaLavagna: boolean): number {
  const [visto, setVisto] = useState<string | null>(null)
  const [quante, setQuante] = useState(0)
  if (sfondo !== visto) {
    setVisto(sfondo)
    if (sfondo !== null && !allaLavagna) {
      setQuante(quante + 1)
    }
  }
  if (allaLavagna && quante > 0) {
    setQuante(0)
  }
  return quante
}

/** Una bella notizia: dopo un po' se ne va da sola. */
function Notizia({ testo }: { testo: string }) {
  const [passata, setPassata] = useState(false)
  useEffect(() => {
    const sveglia = setTimeout(() => setPassata(true), DURATA_AVVISO)
    return () => clearTimeout(sveglia)
  }, [])
  return passata ? null : <p className="stanza-avviso">{testo}</p>
}

interface ProprietaAvvisi extends Comune {
  sessione: Sessione
  suoni: Suoni
  allaLavagna: boolean // la sta guardando
  problema: string
  suChiudi: () => void
}

/** Quello che va saputo subito: richieste da decidere, a chi tocca parlare, rete caduta, errori. */
function Avvisi(proprieta: ProprietaAvvisi) {
  const { stanza, stato, io, ioPersona, sessione, suoni, allaLavagna, problema, suChiudi } = proprieta
  const { avviso, schermoDi, chiamata } = stanza
  const giornataValida = useGiornataValida(sessione)
  const oggettoNuovo = useOggettoNuovo(stato)
  const pagineNuove = usePagineNuove(stanza.sfondo, allaLavagna)
  const [avvisoLetto, setAvvisoLetto] = useState(0)

  useEffect(() => {
    if (avviso === null) {
      return
    }
    const sveglia = setTimeout(() => setAvvisoLetto(avviso.numero), DURATA_AVVISO)
    return () => clearTimeout(sveglia)
  }, [avviso])

  // sullo schermo di qualcuno decide solo lui, per il resto host e teacher
  const daDecidere = []
  for (const richiesta of stato.richieste) {
    let decidoIo = ioPersona.ruolo !== 'student'
    if (richiesta.cosa === 'scrivi_su_schermo') {
      decidoIo = schermoDi === io
    }
    if (decidoIo) {
      daDecidere.push(richiesta)
    }
  }
  const staccato = chiamata!.stato === 'persa' && chiamata!.tolto

  return (
    <div className="stanza-avvisi">
      <div role="status">
        {stanza.collegamento === 'rientro' && (
          <p className="stanza-avviso">
            Connection lost. Getting you back in, your seat is saved.
            {chiamata!.stato === 'accesa' && ' You can keep talking.'}
          </p>
        )}
        {stato.turno !== null && stato.turno !== io && (
          <p className="stanza-avviso">{nomeDi(stato, stato.turno)} has the floor.</p>
        )}
        {staccato && (
          <p className="stanza-avviso">
            You left the call because “Still here?” got no answer. You are still in the room.
          </p>
        )}
        {giornataValida && <Notizia testo="Today counts." />}
        {oggettoNuovo !== null && (
          <Notizia key={oggettoNuovo} testo={'New in the room: ' + nomiOggetti([oggettoNuovo]) + '.'} />
        )}
        {pagineNuove > 0 && <Notizia key={pagineNuove} testo="There is a page on the board." />}
      </div>
      {/* la riga c'è sempre, anche vuota: se nascesse insieme alla scritta, chi ascolta la pagina non la sentirebbe */}
      <div className={suoni.chiede ? 'stanza-avviso' : undefined}>
        <p role="status">{suoni.chiede && 'Room sounds are on.'}</p>
        {suoni.chiede && (
          <button
            type="button"
            className="bottone chiaro"
            onClick={() => suoni.scegli(false)}
            onFocus={() => suoni.setSulTasto(true)}
            onBlur={() => suoni.setSulTasto(false)}
          >
            Turn off
          </button>
        )}
      </div>
      {stato.turno === io && (
        <div className="stanza-avviso">
          <p role="status">You have the floor.</p>
          <button
            type="button"
            className="bottone sole"
            onClick={() => stanza.invia('passa_turno', { id_utente: null })}
          >
            I'm done
          </button>
        </div>
      )}
      <div role="alert">
        {daDecidere.map(({ id_utente, cosa }) => (
          <div key={id_utente + cosa} className="stanza-avviso">
            <p>
              {nomeDi(stato, id_utente)} wants to {NOMI_PERMESSI[cosa]}.
            </p>
            <button
              type="button"
              className="bottone sole"
              onClick={() => stanza.invia('rispondi_permesso', { id_utente, cosa, concesso: true })}
            >
              Allow
            </button>
            <button
              type="button"
              className="bottone chiaro"
              onClick={() => stanza.invia('rispondi_permesso', { id_utente, cosa, concesso: false })}
            >
              Not now
            </button>
          </div>
        ))}
        {avviso !== null && avviso.numero !== avvisoLetto && (
          <p className="stanza-avviso">{avviso.messaggio}</p>
        )}
        {problema !== '' && (
          <div className="stanza-avviso">
            <p>{problema}</p>
            <button type="button" className="bottone chiaro" onClick={suChiudi}>
              OK
            </button>
          </div>
        )}
      </div>
    </div>
  )
}

function secondiFinoA(ora: string, scarto: number): number {
  return Math.max(0, (Date.parse(ora) - Date.now() - scarto) / 1000)
}

interface ProprietaAncoraQui {
  entro: string | null // null = non ha risposto in tempo
  inChiamata: boolean
  scarto: number
  suRisposta: () => void
}

/** Ogni 45 minuti il server chiede a tutti se ci sono ancora. Senza risposta il tempo smette di contare. */
function AncoraQui({ entro, inChiamata, scarto, suRisposta }: ProprietaAncoraQui) {
  const finestra = useRef<HTMLDialogElement>(null)
  useSecondi()

  useEffect(() => {
    const aperta = finestra.current!
    aperta.showModal()
    return () => aperta.close()
  }, [])

  const chiede = entro !== null
  useEffect(() => {
    if (!chiede) {
      return
    }
    suona(NOTE_CI_SEI)
    const richiamo = setInterval(() => suona(NOTE_CI_SEI), PAUSA_CI_SEI)
    return () => clearInterval(richiamo)
  }, [chiede])

  useEffect(() => {
    // chi studia spesso ha davanti un'altra scheda: la domanda si legge anche da lì
    const titolo = document.title
    document.title = chiede ? 'Still here? · Besidely' : 'Time paused · Besidely'
    return () => {
      document.title = titolo
    }
  }, [chiede])

  return (
    <dialog
      ref={finestra}
      className="cartellino finestra stanza-finestra"
      aria-labelledby="ancora-qui"
      onCancel={(evento) => {
        evento.preventDefault() // anche chi preme Esc è qui
        suRisposta()
      }}
    >
      {entro !== null ? (
        <>
          <h2 id="ancora-qui">Still here?</h2>
          <p>
            Tap in the next <strong>{orologio(secondiFinoA(entro, scarto))}</strong>, or the time since your
            last tap won't count. Your streak is safe.
          </p>
          {inChiamata && <p>Without an answer the call closes for you too.</p>}
        </>
      ) : (
        <>
          <h2 id="ancora-qui">Your time is paused</h2>
          <p>We got no answer, so the time since your last tap doesn't count. Your streak is safe.</p>
        </>
      )}
      <button type="button" className="bottone sole" autoFocus onClick={suRisposta}>
        {chiede ? "I'm here" : "I'm back"}
      </button>
    </dialog>
  )
}

// ---------- Il luogo in 3D ----------

interface ProprietaTela {
  luogo: string
  libero: Libero | null // si disegna solo quando si sa quanto spazio c'è
  ferma: boolean // il 3D non c'è: si vede l'immagine del luogo
  suFerma: (ferma: boolean) => void
  fatica: Fatica // se il computer è lento il 3D si alleggerisce, e in fondo si toglie
  suFatica: (fatica: Fatica) => void
  children: (libero: Libero) => ReactNode
}

/** Sta accanto al luogo: compare solo quando i suoi modelli sono arrivati, e lo dice. */
function Arrivato({ suArrivato }: { suArrivato: () => void }) {
  useEffect(suArrivato, [suArrivato])
  return null
}

/** La tela su cui si disegna il luogo. Dalla luce della home a quella del luogo si passa piano, in dissolvenza. */
function Tela({ luogo, libero, ferma, suFerma, fatica, suFatica, children }: ProprietaTela) {
  const [pronta, setPronta] = useState(false)
  const { conta } = fatica
  const gradino = useGradino(fatica.gradino)
  const suArrivato = useCallback(() => setPronta(true), [])

  /** Un telefono può togliere la grafica 3D a pagina aperta, e poi ridarla. */
  function guardaGrafica({ gl }: RootState) {
    gl.domElement.addEventListener('webglcontextlost', () => {
      // togliendo la scena la grafica si perde per forza: conta solo se la tela è ancora nella pagina
      if (gl.domElement.isConnected) {
        suFerma(true)
      }
    })
    gl.domElement.addEventListener('webglcontextrestored', () => suFerma(false))
  }

  return (
    <>
      <img className="stanza-ferma" src={'/luoghi/' + luogo + '.webp'} alt="" />
      {libero !== null && gradino < SENZA_SCENA && (
        <SenzaScena suRotta={() => suFerma(true)}>
          <Canvas
            className={pronta && !ferma ? 'stanza-viva pronta' : 'stanza-viva'}
            shadows="percentage"
            dpr={finezza(gradino)}
            gl={{ toneMapping: TONO_VIVIDO }}
            onCreated={guardaGrafica}
          >
            <Suspense fallback={null}>
              <Respiro gradino={gradino} suGradino={(piu) => suFatica({ gradino: piu, conta })} conta={conta}>
                {children(libero)}
                <Arrivato suArrivato={suArrivato} />
              </Respiro>
            </Suspense>
          </Canvas>
        </SenzaScena>
      )}
    </>
  )
}

/** Se un modello non si carica, o il computer non sa disegnare in 3D, il resto della stanza continua. */
class SenzaScena extends Component<{ suRotta: () => void; children: ReactNode }> {
  state = { rotta: false }

  static getDerivedStateFromError() {
    return { rotta: true }
  }

  componentDidCatch() {
    this.props.suRotta()
  }

  render() {
    return this.state.rotta ? null : this.props.children
  }
}

/** Chi resta tiene il suo posto, chi arriva prende il primo libero. */
function assegnaPosti(posti: (string | null)[], persone: PersonaStanza[]): (string | null)[] {
  const presenti: string[] = []
  for (const persona of persone) {
    presenti.push(persona.id)
  }
  const nuovi: (string | null)[] = []
  for (const id of posti) {
    nuovi.push(id !== null && presenti.includes(id) ? id : null)
  }
  for (const id of presenti) {
    if (!nuovi.includes(id)) {
      nuovi[nuovi.indexOf(null)] = id // un posto libero c'è sempre: il server fa entrare al massimo sei persone
    }
  }
  return nuovi
}

function cosaHaInMano(stanza: StanzaAperta, persona: PersonaStanza): InMano | null {
  const { mostra, id } = persona
  const video = stanza.chiamata!.video[id]
  if (mostra === null) {
    return null
  }
  if (mostra.cosa === 'foto' && stanza.foto[id] !== undefined) {
    return { cosa: 'foto', immagine: stanza.foto[id], dal_vivo: mostra.dal_vivo }
  }
  if (mostra.cosa === 'video' && video !== undefined) {
    return { cosa: 'video', flusso: video, dal_vivo: mostra.dal_vivo }
  }
  if (mostra.cosa === 'cartello') {
    return { cosa: 'cartello', testo: mostra.testo }
  }
  return null
}

function gestoDi(reazioni: Reazione[], id: string): Gesto | null {
  let gesto = null
  for (const reazione of reazioni) {
    if (reazione.da === id && REAZIONI[reazione.nome] !== undefined) {
      gesto = REAZIONI[reazione.nome].gesto
    }
  }
  return gesto
}

/** L'immagine pronta da disegnare. null finché non è arrivata. */
function useImmagine(indirizzo: string | null): HTMLImageElement | null {
  const [caricata, setCaricata] = useState<HTMLImageElement | null>(null)

  useEffect(() => {
    if (indirizzo === null) {
      return
    }
    const nuova = new Image()
    nuova.onload = () => setCaricata(nuova)
    nuova.src = indirizzo
    return () => {
      nuova.onload = null // intanto la pagina è cambiata
    }
  }, [indirizzo])

  if (caricata === null || caricata.src !== indirizzo) {
    return null
  }
  return caricata
}

const ORDINE = ['1st', '2nd', '3rd', '4th', '5th', '6th']

/** Sotto il nome sul ripiano ci sta poco: solo quello che serve sapere guardando la scena. */
function comeSta(stato: StatoStanza, persona: PersonaStanza): string {
  if (!persona.collegato) {
    return 'Reconnecting…'
  }
  if (persona.assente) {
    return 'Away'
  }
  if (persona.mano_alzata) {
    return 'Hand up, ' + ORDINE[stato.coda_mani.indexOf(persona.id)]
  }
  if (stato.turno === persona.id) {
    return 'Talking now'
  }
  return ''
}

interface ProprietaScena extends Comune {
  posti: (string | null)[]
  suInvita: () => void
  fatica: Fatica
  suFatica: (fatica: Fatica) => void
  sid?: SidAccanto
}

function chiSpiegaAdesso(stato: StatoStanza): string | null {
  if ('chi' in stato.gioco) {
    return stato.gioco.chi
  }
  return null
}

function comeAvatar(stanza: StanzaAperta, persona: PersonaStanza): ProprietaAvatar {
  return {
    avatar: persona.avatar,
    dorme: !persona.collegato || persona.assente, // gli si tiene il posto: si addormenta lì
    mano: persona.mano_alzata,
    gesto: gestoDi(stanza.reazioni, persona.id),
    inMano: cosaHaInMano(stanza, persona),
    volume: () => stanza.chiamata!.volume(persona.id),
  }
}

/** Quello che si legge sopra la testa di una persona. */
function targhettaDi({ stanza, stato, io }: Comune, persona: PersonaStanza): ReactNode {
  let dice
  for (const reazione of stanza.reazioni) {
    if (reazione.da === persona.id) {
      dice = REAZIONI[reazione.nome]?.testo ?? reazione.nome
    }
  }
  return (
    <Targhetta nome={persona.id === io ? 'You' : persona.soprannome} dice={dice}>
      <small>{comeSta(stato, persona)}</small>
      {persona.in_chiamata && <Livello misura={() => stanza.chiamata!.volume(persona.id)} />}
    </Targhetta>
  )
}

/** Quanto spazio c'è per le persone, e dove: cambia aprendo il pannello o girando il telefono. */
function useLibero(riquadro: RefObject<HTMLElement | null>): Libero | null {
  const [libero, setLibero] = useState<Libero | null>(null)
  useEffect(() => {
    const elemento = riquadro.current!
    const guardia = new ResizeObserver(() => {
      const { left, top, width, height } = elemento.getBoundingClientRect()
      if (width > 0 && height > 0) {
        setLibero({ x: left, y: top, largo: width, alto: height })
      }
    })
    guardia.observe(elemento)
    return () => guardia.disconnect()
  }, [riquadro])
  return libero
}

/** Le persone nel luogo, con i nomi sopra le teste e un posto per invitare. */
function Scena(proprieta: ProprietaScena) {
  const { stanza, stato, io, posti, suInvita, fatica, suFatica, sid } = proprieta
  const lavagna = useLavagna(stanza.tratti, stato.foglio, useImmagine(stanza.sfondo))
  // un foglio bianco acceso darebbe fastidio: finché è vuoto si vede la lavagna del luogo
  const pulita = stanza.sfondo === null && !stanza.tratti.some((tratto) => tratto.foglio === stato.foglio)
  const riquadro = useRef<HTMLDivElement>(null)
  const scritte = useRef<HTMLDivElement>(null)
  const libero = useLibero(riquadro)
  const [ferma, setFerma] = useState(false)
  const inPausa = fatica.gradino === SENZA_SCENA
  const senzaScena = ferma || inPausa

  function riaccendi() {
    suFatica(RIMESSA)
    riquadro.current!.focus() // il tasto toccato sparisce: chi usa la tastiera riparte da qui
  }

  const persone: (InScena | null)[] = []
  const sopra: ReactNode[] = [] // cosa si legge su ogni posto
  const segnati: number[] = []
  const nomi = []
  let spiega = null
  let squillano = 0
  let invitato = false
  for (let posto = 0; posto < POSTI; posto++) {
    const persona = trovaPersona(stato, posti[posto])
    if (persona !== null) {
      if (persona.id === chiSpiegaAdesso(stato)) {
        spiega = posto
      }
      nomi.push(persona.id === io ? 'you' : persona.soprannome)
      persone.push({ ...comeAvatar(stanza, persona), chi: persona.id })
      sopra.push(targhettaDi(proprieta, persona))
      continue
    }
    persone.push(null)
    if (squillano < stato.inviti.length || !invitato) {
      segnati.push(posto)
    }
    if (squillano < stato.inviti.length) {
      sopra.push(
        <Targhetta nome={stato.inviti[squillano].soprannome}>
          <small>ringing…</small>
        </Targhetta>,
      )
      squillano++
    } else if (!invitato) {
      sopra.push(
        <button type="button" className="stanza-invita" onClick={suInvita}>
          <Icona disegno={ICONE.piu} />
          <span>Call a friend</span>
        </button>,
      )
      invitato = true
    } else {
      sopra.push(null)
    }
  }

  return (
    <div className="stanza-tela" ref={riquadro} tabIndex={-1}>
      <div className="stanza-luogo" role="img" aria-label={'Room with ' + nomi.join(', ')}>
        <Tela
          luogo={stato.luogo}
          libero={libero}
          ferma={ferma}
          suFerma={setFerma}
          fatica={fatica}
          suFatica={suFatica}
        >
          {(libero) => (
            <Luogo3D
              quale={stato.luogo}
              stanza={stato.codice}
              io={io}
              scarto={stanza.scarto}
              persone={persone}
              segnati={segnati}
              scritte={scritte}
              libero={libero}
              spiega={spiega}
              lavagna={pulita ? null : lavagna}
              schermo={stanza.chiamata!.schermo}
              oggetti={stato.stanza_mese === null ? [] : stato.stanza_mese.oggetti}
              sid={sid}
            />
          )}
        </Tela>
      </div>
      {!senzaScena && (
        <div className="stanza-luogo stanza-scritte" ref={scritte}>
          {sopra.map((scritta, posto) => (
            <div key={posto}>{scritta}</div>
          ))}
        </div>
      )}
      {/* un altro elemento, e non lo stesso con un'altra classe: Luogo3D scrive la posizione addosso a quelli sopra */}
      <div className="stanza-fila">
        {senzaScena && sopra.map((scritta, posto) => <div key={posto}>{scritta}</div>)}
        {ferma && <p>The 3D room can't be shown here. Everything else works.</p>}
        {/* c'è anche vuoto: chi ascolta la pagina sente un testo solo se arriva in un posto che c'era già */}
        <p role="status">
          {inPausa && !ferma && (
            <>
              We paused the 3D to keep your call smooth.{' '}
              <button type="button" className="bottone chiaro" onClick={riaccendi}>
                Bring it back
              </button>
            </>
          )}
        </p>
      </div>
      <div className="nascosto" role="log" aria-label="Reactions">
        {stanza.reazioni.map((reazione) => (
          <p key={reazione.numero}>
            {nomeDi(stato, reazione.da)}: {REAZIONI[reazione.nome]?.testo ?? reazione.nome}
          </p>
        ))}
      </div>
    </div>
  )
}

/** Il nome sopra la testa di una persona, con la reazione ancora più su. */
function Targhetta({ nome, dice, children }: { nome: string; dice?: string; children: ReactNode }) {
  return (
    <div className="stanza-nome">
      {dice !== undefined && (
        <p className="fumetto" aria-hidden="true">
          {dice}
        </p>
      )}
      <div>
        <strong>{nome}</strong>
        {children}
      </div>
    </div>
  )
}

// ---------- I PDF ----------

function NoteInArrivo() {
  return (
    <p className="stanza-vuoto" role="status">
      Opening your notes…
    </p>
  )
}

/** Il lettore non si è scaricato: la stanza e la chiamata continuano senza. */
function NoteRotte() {
  return (
    <p className="stanza-vuoto" role="alert">
      The PDFs didn't load. Check your connection and refresh the page: you come straight back to this room.
    </p>
  )
}

// ---------- Lavagna e schermo condiviso ----------

/** Chi può cambiare pagina e sfondo per tutti: host, teacher e chi spiega in Teach It. Chi ha solo la penna no. */
function puoVoltare(stato: StatoStanza, ioPersona: PersonaStanza): boolean {
  const spiega = 'chi' in stato.gioco && stato.gioco.chi === ioPersona.id
  return ioPersona.ruolo !== 'student' || spiega
}

interface ProprietaFoglio extends Comune {
  suSchermo: boolean // si scrive sopra lo schermo di qualcuno, invece che sulla lavagna
  prova: Prova
}

function Foglio({ stanza, stato, io, ioPersona, suSchermo, prova }: ProprietaFoglio) {
  const permesso: Permesso = suSchermo ? 'scrivi_su_schermo' : 'lavagna'
  const foglio = suSchermo ? FOGLIO_SCHERMO : stato.foglio
  const posso = stanza.posso(permesso)
  const volto = puoVoltare(stato, ioPersona)
  const schermo = stanza.chiamata!.schermo
  let decidoIo = ioPersona.ruolo !== 'student'
  if (suSchermo) {
    decidoIo = stanza.schermoDi === io
  }

  let chiesto = false
  for (const richiesta of stato.richieste) {
    if (richiesta.id_utente === io && richiesta.cosa === permesso) {
      chiesto = true
    }
  }
  const nomi: Record<string, string> = {}
  for (const persona of stato.persone) {
    nomi[persona.id] = persona.soprannome
  }

  // in sei non si capisce da soli di chi è lo schermo. Sulla lavagna, a chi ci può scrivere, non si dice niente
  const avviso: string[] = []
  if (suSchermo && stanza.schermoDi === io) {
    avviso.push('Your screen. Everyone in the call can see it.')
  } else {
    if (suSchermo) {
      avviso.push(nomeDi(stato, stanza.schermoDi) + "'s screen.")
    }
    if (chiesto && !posso) {
      avviso.push('You asked to write. Waiting for an answer.')
    } else if (!posso) {
      avviso.push('You can look, but not write yet.')
    } else if (suSchermo) {
      avviso.push('You can write on it.')
    }
  }

  function voltaPagina(nuovo: number) {
    stanza.invia('foglio', { foglio: nuovo })
  }

  async function mettiSfondo(file: File) {
    const immagine = await createImageBitmap(file)
    const sfondo = rimpicciolisci(immagine, LATO_SFONDO, CARATTERI_SFONDO)
    immagine.close()
    stanza.invia('foglio', { foglio, sfondo })
  }

  if (suSchermo && schermo === null) {
    return (
      <p className="stanza-vuoto">
        {nomeDi(stato, stanza.schermoDi)} is sharing a screen. Join the call to see it.
      </p>
    )
  }

  return (
    <div className="stanza-foglio">
      <Lavagna
        foglio={foglio}
        quantiFogli={stato.fogli}
        suFoglio={volto ? voltaPagina : undefined}
        tratti={stanza.tratti}
        io={io}
        nomi={nomi}
        sfondo={stanza.sfondo ?? undefined}
        schermo={suSchermo ? schermo! : undefined}
        puoScrivere={posso}
        avviso={avviso.join(' ')}
        suTratto={stanza.scrivi}
        suCancella={stanza.cancella}
      />
      <div className="fila">
        {!posso && (
          <button
            type="button"
            className="bottone sole piccolo"
            disabled={chiesto}
            onClick={() => stanza.invia('chiedi_permesso', { cosa: permesso })}
          >
            {chiesto ? 'Asked' : 'Ask to write'}
          </button>
        )}
        {volto && !suSchermo && (
          <SceltaFile
            nome="Picture on this page"
            tipi="image/*"
            suFile={(file) => prova(() => mettiSfondo(file))}
          />
        )}
        {volto && !suSchermo && stanza.sfondo !== null && (
          <button
            type="button"
            className="bottone chiaro piccolo"
            onClick={() => stanza.invia('foglio', { foglio, sfondo: null })}
          >
            Remove picture
          </button>
        )}
        {decidoIo && (
          <button
            type="button"
            className="bottone chiaro piccolo"
            onClick={() => confirm('Erase everything here?') && stanza.pulisci(foglio)}
          >
            Erase all
          </button>
        )}
      </div>
    </div>
  )
}

// ---------- Persone ----------

const NOMI_RUOLI = { host: 'Host', teacher: 'Teacher', student: '' }

function Persone({ stanza, stato, io, ioPersona, prova }: Comune & { prova: Prova }) {
  // gli id degli amici e di chi ho bloccato: accanto a loro niente "Add friend". null finché non arrivano
  const [senzaTasto, setSenzaTasto] = useState<string[] | null>(null)
  const [chiesti, setChiesti] = useState<string[]>([]) // a chi l'ho già chiesto, e non ha ancora risposto

  useEffect(() => {
    let attuale = true
    prova(async () => {
      const trovati = await leggiAmici()
      const { inviate, bloccati } = await leggiRichiesteAmicizia()
      if (attuale) {
        setSenzaTasto([...trovati.map((amico) => amico.id), ...bloccati])
        setChiesti(inviate.map((persona) => persona.id))
      }
    })
    return () => {
      attuale = false
    }
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  /** Se l'altra persona l'aveva già chiesto a me, vale come un sì. */
  async function chiedi(id: string) {
    const amicizia = await chiediAmiciziaQui(stato.codice, id)
    if (amicizia.stato === 'amici') {
      setSenzaTasto((attuali) => [...attuali!, id])
    } else {
      setChiesti((attuali) => [...attuali, id])
    }
  }

  // prima chi ha la mano alzata, in ordine di arrivo: è la coda per parlare
  const inFila: PersonaStanza[] = []
  for (const id of stato.coda_mani) {
    inFila.push(trovaPersona(stato, id)!)
  }
  for (const persona of stato.persone) {
    if (!persona.mano_alzata) {
      inFila.push(persona)
    }
  }
  return (
    <>
      <ul className="stanza-persone">
        {inFila.map((persona) => (
          <li key={persona.id}>
            <p>
              <strong>{persona.soprannome}</strong>
              {persona.id === io && ' (you)'} <small>{descriviPersona(stato, persona)}</small>
            </p>
            <Ritratto soggetto={{ avatar: persona.avatar }} nome={persona.soprannome} />
            {persona.in_chiamata && <Livello misura={() => stanza.chiamata!.volume(persona.id)} />}
            {persona.id !== io && senzaTasto !== null && !senzaTasto.includes(persona.id) && (
              <ChiediAmicizia
                nome={persona.soprannome}
                chiesto={chiesti.includes(persona.id)}
                chiedi={() => prova(() => chiedi(persona.id))}
              />
            )}
            {persona.id !== io && (
              <Gestisci stanza={stanza} stato={stato} io={io} ioPersona={ioPersona} persona={persona} />
            )}
          </li>
        ))}
      </ul>
      {stato.persone.length === 1 && stato.id_gruppo === null && (
        <p>There's room for five friends. Open Invite to share the code.</p>
      )}
    </>
  )
}

/** Chi è entrato col link di solito non è ancora un amico: da qui glielo si chiede, senza passarsi un altro codice. */
function ChiediAmicizia({ nome, chiesto, chiedi }: { nome: string; chiesto: boolean; chiedi: () => void }) {
  return (
    <div role="status">
      {chiesto && <small>Request sent</small>}
      {!chiesto && (
        <button type="button" className="bottone chiaro piccolo" onClick={chiedi}>
          Add friend<span className="nascosto">: {nome}</span>
        </button>
      )}
    </div>
  )
}

function descriviPersona(stato: StatoStanza, persona: PersonaStanza): string {
  const parti = []
  if (persona.ruolo !== 'student') {
    parti.push(NOMI_RUOLI[persona.ruolo])
  }
  if (!persona.collegato) {
    parti.push('reconnecting')
  } else if (persona.in_chiamata) {
    parti.push('in the call')
  }
  if (persona.mano_alzata) {
    parti.push('hand up, number ' + (stato.coda_mani.indexOf(persona.id) + 1))
  }
  if (stato.turno === persona.id) {
    parti.push('has the floor')
  }
  if (persona.mostra !== null) {
    if (persona.mostra.cosa === 'cartello') {
      parti.push('sign: “' + persona.mostra.testo + '”')
    } else {
      const frasi = { foto: 'showing a photo', video: 'on video', schermo: 'sharing a screen' }
      parti.push(frasi[persona.mostra.cosa])
    }
  }
  return parti.join(' · ')
}

/** Quanto forte parla qualcuno. Cambia dieci volte al secondo: si tocca la barra senza ridisegnare la pagina. */
function Livello({ misura }: { misura: () => number }) {
  const barra = useRef<HTMLSpanElement>(null)
  const ultima = useRef(misura)
  useEffect(() => {
    ultima.current = misura
  })
  useEffect(() => {
    const elemento = barra.current!
    const battito = setInterval(() => {
      elemento.style.transform = 'scaleX(' + Math.min(1, ultima.current() * 2) + ')'
    }, 100)
    return () => clearInterval(battito)
  }, [])
  return (
    <span className="stanza-livello" aria-hidden="true">
      <span ref={barra} />
    </span>
  )
}

interface Azione {
  nome: string
  fai: () => void
}

/** Quello che posso fare con un'altra persona. Il server ricontrolla tutto: qui non si offre l'impossibile. */
function Gestisci({ stanza, stato, io, ioPersona, persona }: Comune & { persona: PersonaStanza }) {
  const { id, soprannome } = persona
  const guido = ioPersona.ruolo !== 'student'
  const spiego = 'chi' in stato.gioco && stato.gioco.chi === io
  const azioni: Azione[] = []

  function aggiungiPermesso(cosa: Permesso, siPuo: string, basta: string) {
    if (persona.permessi.includes(cosa)) {
      azioni.push({ nome: basta, fai: () => stanza.invia('togli_permesso', { id_utente: id, cosa }) })
    } else {
      const risposta = { id_utente: id, cosa, concesso: true }
      azioni.push({ nome: siPuo, fai: () => stanza.invia('rispondi_permesso', risposta) })
    }
  }

  function rendiHost() {
    if (confirm('Make ' + soprannome + ' the host? You will not be the host anymore.')) {
      stanza.invia('ruolo', { id_utente: id, ruolo: 'host' })
    }
  }

  function allontana() {
    if (confirm('Remove ' + soprannome + "? They can't come back to this room.")) {
      stanza.invia('allontana', { id_utente: id })
    }
  }

  if (guido || spiego) {
    if (stato.turno === id) {
      azioni.push({ nome: 'End their turn', fai: () => stanza.invia('passa_turno', { id_utente: null }) })
    } else {
      azioni.push({ nome: 'Give the floor', fai: () => stanza.invia('passa_turno', { id_utente: id }) })
    }
  }
  if (guido && persona.ruolo === 'student') {
    aggiungiPermesso('lavagna', 'Let them write on the board', 'Stop writing on the board')
    aggiungiPermesso('schermo', 'Let them share their screen', 'Stop screen sharing')
  }
  if (stanza.schermoDi === io) {
    aggiungiPermesso('scrivi_su_schermo', 'Let them write on my screen', 'Stop writing on my screen')
  }
  if (ioPersona.ruolo === 'host') {
    if (persona.ruolo === 'student') {
      const promosso = { id_utente: id, ruolo: 'teacher' as const }
      azioni.push({ nome: 'Make teacher', fai: () => stanza.invia('ruolo', promosso) })
    } else {
      const studente = { id_utente: id, ruolo: 'student' as const }
      azioni.push({ nome: 'Make student', fai: () => stanza.invia('ruolo', studente) })
    }
    azioni.push({ nome: 'Make host', fai: rendiHost })
    azioni.push({ nome: 'Remove from room', fai: allontana })
  }
  if (azioni.length === 0) {
    return null
  }
  return (
    <details>
      <summary>
        Options<span className="nascosto"> for {soprannome}</span>
      </summary>
      <div className="fila">
        {azioni.map((azione) => (
          <button key={azione.nome} type="button" className="bottone chiaro piccolo" onClick={azione.fai}>
            {azione.nome}
          </button>
        ))}
      </div>
    </details>
  )
}

// ---------- Chat ----------

function Chat({ stanza, stato, io }: Comune) {
  const [testo, setTesto] = useState('')
  const [perso, setPerso] = useState(false)
  const righe = useRef<HTMLDivElement>(null)
  const zitti = stato.timer.fase === 'esame'

  useEffect(() => {
    righe.current!.scrollTop = righe.current!.scrollHeight
  }, [stanza.chat.length])

  function manda(evento: FormEvent) {
    evento.preventDefault()
    if (testo.trim() === '') {
      return
    }
    const partito = stanza.scriviInChat(testo.trim())
    setPerso(!partito)
    if (partito) {
      setTesto('')
    }
  }

  return (
    <div className="stanza-chat">
      <div ref={righe} role="log" aria-label="Chat" tabIndex={0}>
        {stanza.chat.length === 0 && <p>No messages yet. They disappear when you leave the room.</p>}
        {stanza.chat.map((riga) => (
          <p key={riga.numero} className={riga.da === io ? 'mia' : ''}>
            <strong>{nomeDi(stato, riga.da)}:</strong> {riga.testo}
          </p>
        ))}
      </div>
      {perso && (
        <p className="errore" role="alert">
          Not sent: you are offline. Try again in a moment.
        </p>
      )}
      <form onSubmit={manda} className="campo riga-codice">
        <input
          aria-label="Message"
          placeholder={zitti ? 'Chat opens again at the next break' : 'Message'}
          value={testo}
          maxLength={500}
          disabled={zitti}
          onChange={(evento) => setTesto(evento.target.value)}
        />
        <button type="submit" className="bottone" disabled={zitti}>
          Send
        </button>
      </form>
    </div>
  )
}

// ---------- Chiamare gli amici ----------

interface DaChiamare {
  id: string
  soprannome: string
  avatar: Avatar
}

/** Nella stanza di un gruppo si chiama il gruppo, nelle altre gli amici. */
async function leggiChiChiamare(idGruppo: string | null, io: string): Promise<DaChiamare[]> {
  if (idGruppo === null) {
    return leggiAmici()
  }
  const trovati = []
  for (const gruppo of await leggiGruppi()) {
    if (gruppo.id === idGruppo) {
      for (const persona of gruppo.persone) {
        if (persona.stato === 'membro' && persona.id !== io) {
          trovati.push(persona)
        }
      }
    }
  }
  return trovati
}

function Chiama({ stato, io, prova }: Comune & { prova: Prova }) {
  const [amici, setAmici] = useState<DaChiamare[] | null>(null)
  const [chiamati, setChiamati] = useState<string[]>([])
  const [copiato, setCopiato] = useState(false)

  useEffect(() => {
    let attuale = true
    prova(async () => {
      const trovati = await leggiChiChiamare(stato.id_gruppo, io)
      if (attuale) {
        setAmici(trovati)
      }
    })
    return () => {
      attuale = false
    }
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [stato.id_gruppo, io])

  const squillano: string[] = []
  for (const invito of stato.inviti) {
    squillano.push(invito.id)
  }

  async function chiama(id: string) {
    await invitaInStanza(stato.codice, [id])
    setChiamati((attuali) => [...attuali, id])
  }

  /** Una frase intera: chi la riceve in chat può non aver mai sentito Besidely. Come nella pagina degli amici. */
  async function copiaInvito() {
    const indirizzo = window.location.origin + '/room/' + stato.codice
    // niente punto dopo l'indirizzo: alcune chat lo attaccano al collegamento
    const frase = 'Study with me on Besidely: ' + indirizzo + ' The room code is ' + stato.codice
    await navigator.clipboard.writeText(frase)
    setCopiato(true)
    setTimeout(() => setCopiato(false), 2000)
  }

  function comeVa(id: string): string {
    if (trovaPersona(stato, id) !== null) {
      return 'here'
    }
    if (squillano.includes(id)) {
      return 'ringing…'
    }
    return chiamati.includes(id) ? "can't join right now" : ''
  }

  return (
    <div className="stanza-studio">
      {stato.id_gruppo === null ? (
        <div className="codice">
          <p>
            Room code: <strong>{stato.codice}</strong>
          </p>
          <button type="button" className="bottone chiaro piccolo" onClick={() => prova(copiaInvito)}>
            <span aria-live="polite">{copiato ? 'Copied' : 'Copy invite'}</span>
          </button>
        </div>
      ) : (
        <p>Only group members can join this room. An admin can add people from the group page.</p>
      )}
      {amici === null && <p>Loading…</p>}
      {amici !== null && amici.length === 0 && stato.id_gruppo === null && (
        <p>Send the invite to a friend you know. Anyone with the link can join this room.</p>
      )}
      <ul className="stanza-persone">
        {amici !== null &&
          amici.map((amico) => (
            <li key={amico.id}>
              <p>
                <strong>{amico.soprannome}</strong> <small role="status">{comeVa(amico.id)}</small>
              </p>
              <Ritratto soggetto={{ avatar: amico.avatar }} nome={amico.soprannome} />
              {trovaPersona(stato, amico.id) === null && (
                <button
                  type="button"
                  className="bottone sole piccolo"
                  disabled={squillano.includes(amico.id)}
                  onClick={() => prova(() => chiama(amico.id))}
                >
                  Call {amico.soprannome}
                </button>
              )}
            </li>
          ))}
      </ul>
    </div>
  )
}

// ---------- Comandi in basso ----------

interface ProprietaComandi extends Comune {
  cassetto: Cassetto | null
  suCassetto: (cassetto: Cassetto | null) => void
  prova: Prova
}

function Comandi({ stanza, stato, ioPersona, cassetto, suCassetto, prova }: ProprietaComandi) {
  const chiamata = stanza.chiamata!
  let inChiamata = 0
  for (const persona of stato.persone) {
    if (persona.in_chiamata) {
      inChiamata = inChiamata + 1
    }
  }
  const quanti = inChiamata > 0 ? ' (' + inChiamata + ' in it)' : ''

  function apri(quale: Cassetto) {
    suCassetto(cassetto === quale ? null : quale)
  }

  return (
    <div className="stanza-barra" role="group" aria-label="Controls">
      {chiamata.stato === 'assente' && <span>Voice is off in this room</span>}
      {chiamata.stato === 'spenta' && (
        <button type="button" className="chiama" onClick={stanza.entraInVoce}>
          <Icona disegno={ICONE.chiama} />
          Join call{quanti}
        </button>
      )}
      {chiamata.stato === 'persa' && (
        <button type="button" className="chiama" onClick={stanza.entraInVoce}>
          <Icona disegno={ICONE.chiama} />
          Rejoin call{quanti}
        </button>
      )}
      {chiamata.stato === 'collegamento' && <span role="status">Connecting the call…</span>}
      {chiamata.stato === 'rientro' && <span role="status">Call: reconnecting…</span>}
      {chiamata.stato === 'accesa' && (
        <button
          type="button"
          aria-pressed={chiamata.microfono}
          onClick={() => prova(() => chiamata.accendiMicrofono(!chiamata.microfono))}
        >
          <Icona disegno={chiamata.microfono ? ICONE.microfono : ICONE.muto} />
          {chiamata.microfono ? 'Mic on' : 'Mic off'}
        </button>
      )}
      <button
        type="button"
        aria-pressed={ioPersona.mano_alzata}
        onClick={() => stanza.invia('mano', { alzata: !ioPersona.mano_alzata })}
      >
        <Icona disegno={ICONE.mano} />
        {ioPersona.mano_alzata ? 'Lower hand' : 'Raise hand'}
      </button>
      <button type="button" aria-expanded={cassetto === 'reagisci'} onClick={() => apri('reagisci')}>
        <Icona disegno={ICONE.reagisci} />
        React
      </button>
      <button type="button" aria-expanded={cassetto === 'mostra'} onClick={() => apri('mostra')}>
        <Icona disegno={ICONE.mostra} />
        Show
      </button>
      <button type="button" aria-expanded={cassetto === 'musica'} onClick={() => apri('musica')}>
        <Icona disegno={ICONE.musica} />
        Music
      </button>
      {chiamata.stato === 'accesa' && (
        <button type="button" className="riaggancia" onClick={() => chiamata.spegni()}>
          <Icona disegno={ICONE.riaggancia} />
          Leave call
        </button>
      )}
      {chiamata.stato === 'accesa' && chiamata.audioBloccato && (
        <button type="button" className="bottone sole stanza-ascolta" onClick={() => chiamata.sbloccaAudio()}>
          Tap to hear the others
        </button>
      )}
    </div>
  )
}

/** Ognuno ha la sua: gli altri non la sentono e non sanno cosa hai scelto. */
function SceltaMusica({ musica, suoni, prova }: { musica: Musica; suoni: Suoni; prova: Prova }) {
  const { preferenze } = usePreferenze()
  return (
    <div className="stanza-musica" role="group" aria-label="Music, only for you">
      <p>Only you can hear it. It gets quieter when someone talks.</p>
      <div className="fila">
        {(Object.keys(NOMI_BRANI) as Brano[]).map((brano) => (
          <button
            key={brano}
            type="button"
            className="bottone chiaro"
            aria-pressed={musica.brano === brano}
            onClick={() => prova(() => musica.scegli(brano))}
          >
            {NOMI_BRANI[brano]}
          </button>
        ))}
      </div>
      <label>
        Volume
        <input
          type="range"
          min={0}
          max={1}
          step={0.05}
          value={musica.volume}
          onChange={(evento) => musica.setVolume(evento.target.valueAsNumber)}
        />
      </label>
      <div className="fila">
        <button
          type="button"
          className="bottone chiaro"
          aria-pressed={suoni.accesi}
          onClick={() => suoni.scegli(!suoni.accesi)}
        >
          Room sounds
        </button>
      </div>
      {suoni.accesi && !preferenze.suoni && <p>Soft sounds is off in Settings.</p>}
    </div>
  )
}

function Reazioni({ stanza }: { stanza: StanzaAperta }) {
  return (
    <div className="fila" role="group" aria-label="Reactions">
      {Object.keys(REAZIONI).map((nome) => (
        <button key={nome} type="button" className="bottone chiaro" onClick={() => stanza.reagisci(nome)}>
          {REAZIONI[nome].testo}
        </button>
      ))}
    </div>
  )
}

/** Le cose che l'avatar può tirare fuori: una foto, un cartello, un video, lo schermo. */
function Mostra({ stanza, ioPersona, prova, suFatto }: Comune & { prova: Prova; suFatto: () => void }) {
  const [cartello, setCartello] = useState('')
  const inVoce = stanza.chiamata!.stato === 'accesa'
  const siPuoCondividere = navigator.mediaDevices?.getDisplayMedia !== undefined // sui telefoni manca

  function mostra(azione: () => Promise<unknown>) {
    prova(async () => {
      await azione()
      suFatto()
    })
  }

  return (
    <div className="fila" role="group" aria-label="Show something">
      <form
        className="campo riga-codice"
        onSubmit={(evento) => {
          evento.preventDefault()
          mostra(() => stanza.mostraCartello(cartello))
        }}
      >
        <input
          aria-label="Text of your sign"
          placeholder="Write a sign"
          value={cartello}
          maxLength={140}
          required
          onChange={(evento) => setCartello(evento.target.value)}
        />
        <button type="submit" className="bottone sole">
          Hold it up
        </button>
      </form>
      <SceltaFile
        nome="Photo"
        tipi="image/*"
        suFile={(file) => mostra(async () => stanza.mostraFoto(await leggiFoto(file)))}
      />
      {inVoce && (
        <button
          type="button"
          className="bottone chiaro"
          onClick={() => mostra(() => stanza.mostraVideo(null))}
        >
          Live camera
        </button>
      )}
      {inVoce && (
        <SceltaFile
          nome="Video from this device"
          tipi="video/*"
          suFile={(file) => mostra(() => stanza.mostraVideo(file))}
        />
      )}
      {inVoce && siPuoCondividere && stanza.posso('schermo') && (
        <button type="button" className="bottone chiaro" onClick={() => mostra(stanza.condividiSchermo)}>
          Share screen
        </button>
      )}
      {siPuoCondividere && !stanza.posso('schermo') && (
        <button
          type="button"
          className="bottone chiaro"
          onClick={() => stanza.invia('chiedi_permesso', { cosa: 'schermo' })}
        >
          Ask to share your screen
        </button>
      )}
      {ioPersona.mostra !== null && (
        <button type="button" className="bottone chiaro" onClick={() => mostra(stanza.mettiVia)}>
          Put it away
        </button>
      )}
      {!inVoce && <p>Join the call to show video or share your screen.</p>}
    </div>
  )
}

// ---------- Studio: tempo, giochi, cambio di modalità ----------

function Studio({
  stanza,
  stato,
  io,
  ioPersona,
  sessione,
  prova,
}: Comune & { sessione: Sessione; prova: Prova }) {
  const { fase } = stato.timer
  const comune = { stanza, stato, io, ioPersona }
  const libera = stato.modalita === 'libera'
  const inScena = stato.stanza_mese

  return (
    <div className="stanza-studio">
      <h2>{NOMI_MODALITA[stato.modalita]}</h2>
      <p>{FRASI_MODALITA[stato.modalita]}</p>
      {'domanda' in stato.gioco && (
        <PannelloQuiz {...comune} gioco={stato.gioco as GiocoQuiz} prova={prova} />
      )}
      {'carta' in stato.gioco && (
        <PannelloCarte {...comune} gioco={stato.gioco as GiocoCarte} prova={prova} />
      )}
      {'argomenti' in stato.gioco && <PannelloSpiega {...comune} gioco={stato.gioco as GiocoSpiega} />}
      {(libera || fase !== 'attesa') && (
        <p>
          {sessione.minuti} min in this session
          {sessione.minutiOggi !== null && ', ' + sessione.minutiOggi + ' today'}
        </p>
      )}
      {sessione.minutiOggi !== null && sessione.oggiVale === false && (
        <p>Study {MINUTI_GIORNATA - sessione.minutiOggi} more min today and it counts for your streak.</p>
      )}
      {fase === 'fine' && <Riepilogo sessione={sessione} prova={prova} />}
      {inScena !== null && inScena.oggetti.length > 0 && (
        <p>
          In this room this month: {nomiOggetti(inScena.oggetti)} ({inScena.oggetti.length} of{' '}
          {inScena.oggetti_totali}).
        </p>
      )}
      {fase === 'attesa' && sessione.esito !== null && <Guadagno esito={sessione.esito} />}
      {staFerma(stato) && ioPersona.ruolo === 'host' && (
        <CambiaModalita key={stato.modalita} stanza={stanza} stato={stato} prova={prova} />
      )}
      {!staFerma(stato) && ioPersona.ruolo === 'host' && (
        <p>You can switch study mode when this session ends.</p>
      )}
    </div>
  )
}

function ComandiTimer({ stanza, stato, ioPersona }: Comune) {
  const { timer, modalita, impostazioni } = stato

  function manda(azione: 'avvia' | 'pausa' | 'salta') {
    stanza.invia('timer', { azione })
  }

  if (ioPersona.ruolo === 'student') {
    return staFerma(stato) ? <p>The host starts the session.</p> : null
  }
  if (staFerma(stato)) {
    return (
      <button type="button" className="bottone sole" onClick={() => manda('avvia')}>
        {timer.fase === 'fine' ? 'Start again' : 'Start'}
      </button>
    )
  }
  const siFerma = modalita !== 'exam_sim' || impostazioni.pause_libere === true
  return (
    <>
      {siFerma && (
        <button type="button" className="chiudi" onClick={() => manda(timer.in_pausa ? 'avvia' : 'pausa')}>
          <Icona disegno={timer.in_pausa ? ICONE.avvia : ICONE.pausa} />
          <span>{timer.in_pausa ? 'Resume' : 'Pause'}</span>
        </button>
      )}
      <button type="button" className="chiudi" onClick={() => manda('salta')}>
        <Icona disegno={ICONE.avanti} />
        <span>{modalita === 'flow' ? 'Finish' : 'Skip ahead'}</span>
      </button>
    </>
  )
}

function Guadagno({ esito }: { esito: EsitoSessione }) {
  if (esito.minuti === 0) {
    return <p role="status">That was too short to count. Next time stay a little longer!</p>
  }
  return (
    <p role="status">
      Done! {esito.minuti} min, +{esito.monete} {esito.monete === 1 ? 'coin' : 'coins'}. Your streak:{' '}
      {esito.streak}.
    </p>
  )
}

function Riepilogo({ sessione, prova }: { sessione: Sessione; prova: Prova }) {
  const [niente, setNiente] = useState(false)
  const { esito, pronta } = sessione

  if (esito !== null) {
    return <Guadagno esito={esito} />
  }
  if (niente) {
    return <p role="status">You joined at the very end: nothing to collect this time.</p>
  }
  return (
    <button
      type="button"
      className="bottone sole"
      disabled={!pronta}
      onClick={() => prova(async () => setNiente((await sessione.concludi()) === null))}
    >
      {pronta ? 'Collect coins' : 'Counting…'}
    </button>
  )
}

/** Da dove prendere domande e carte: i mazzi, e i quiz già creati dai propri documenti. */
function Prepara({ stanza, conQuiz, prova }: { stanza: StanzaAperta; conQuiz: boolean; prova: Prova }) {
  const [mazzi, setMazzi] = useState<Mazzo[]>([])
  const [documenti, setDocumenti] = useState<Documento[]>([])
  const [scelto, setScelto] = useState('')

  useEffect(() => {
    let attuale = true
    prova(async () => {
      const lettiMazzi = await leggiMazzi()
      const lettiDocumenti = conQuiz ? await leggiDocumenti() : []
      if (attuale) {
        setMazzi(lettiMazzi)
        setDocumenti(lettiDocumenti)
      }
    })
    return () => {
      attuale = false
    }
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [conQuiz])

  async function usaMazzo(id: string) {
    const mazzo = await apriMazzo(id)
    const carte = []
    for (const carta of mazzo.carte.slice(0, MASSIMO_DOMANDE)) {
      carte.push({ id: carta.id, fronte: carta.fronte, retro: carta.retro })
    }
    stanza.invia('gioco', { azione: 'prepara', carte })
  }

  async function usaDocumento(id: string) {
    const { quiz } = await leggiMateriali(id)
    if (quiz === null) {
      throw new ErroreServer('manca_quiz', 'This document has no quiz yet. Create it from your notes first.')
    }
    const domande = []
    for (const { testo, scelte, giusta, spiegazione } of quiz.domande.slice(0, MASSIMO_DOMANDE)) {
      domande.push({ testo, scelte, giusta, spiegazione })
    }
    stanza.invia('gioco', { azione: 'prepara', domande })
  }

  function usa(evento: FormEvent) {
    evento.preventDefault()
    const [tipo, id] = scelto.split(' ')
    prova(() => (tipo === 'mazzo' ? usaMazzo(id) : usaDocumento(id)))
  }

  if (mazzi.length === 0 && documenti.length === 0) {
    return <p>You need a deck of cards first: create one, or make it from your notes.</p>
  }
  return (
    <form className="stanza-studio" onSubmit={usa}>
      <label className="campo">
        <span>Play with</span>
        <select value={scelto} required onChange={(evento) => setScelto(evento.target.value)}>
          <option value="">Choose…</option>
          {mazzi.map((mazzo) => (
            <option key={mazzo.id} value={'mazzo ' + mazzo.id}>
              {mazzo.nome} ({mazzo.carte} cards)
            </option>
          ))}
          {documenti.map((documento) => (
            <option key={documento.id} value={'documento ' + documento.id}>
              Quiz: {documento.titolo}
            </option>
          ))}
        </select>
      </label>
      <button type="submit" className="bottone">
        Use it
      </button>
    </form>
  )
}

/** Domande e carte: sfondo, spazi e misura sono quelli scelti nelle impostazioni di lettura. */
function TestoDaStudiare({ children }: { children: ReactNode }) {
  return (
    <div className="lettura">
      <div className="stanza-studio lettura-testo">{children}</div>
    </div>
  )
}

function PannelloQuiz({
  stanza,
  stato,
  io,
  ioPersona,
  gioco,
  prova,
}: Comune & { gioco: GiocoQuiz; prova: Prova }) {
  const [mia, setMia] = useState<number | null>(null) // la mia ultima risposta: il server la rivela solo alla fine
  const { domanda, esito, numero } = gioco
  const guido = ioPersona.ruolo !== 'student'
  const aSquadre = stato.modalita === 'team_battle'
  const ferma = staFerma(stato)
  const risposto = gioco.hanno_risposto.includes(io)

  function rispondi(scelta: number) {
    if (stanza.invia('gioco', { azione: 'rispondi', numero, scelta })) {
      setMia(scelta)
    }
  }

  function comeAndata(scelta: number): string {
    const parti = []
    if (esito !== null && esito.giusta === scelta) {
      parti.push('right answer')
    }
    if (risposto && mia === scelta) {
      parti.push('your answer')
    }
    return parti.length === 0 ? '' : ' (' + parti.join(', ') + ')'
  }

  function puntiDi(persona: PersonaStanza): number {
    return gioco.punti[persona.id] ?? 0
  }

  const classifica = [...stato.persone]
  classifica.sort((una, altra) => puntiDi(altra) - puntiDi(una))
  let diChi = ''
  if (gioco.turno !== null) {
    diChi = gioco.turno === io ? '. Your turn' : '. ' + nomeDi(stato, gioco.turno) + "'s turn"
  }

  return (
    <div className="stanza-studio">
      {ferma && guido && <Prepara stanza={stanza} conQuiz prova={prova} />}
      {ferma && <p>{gioco.totale === 0 ? 'No questions yet.' : gioco.totale + ' questions ready.'}</p>}
      {domanda !== null && (
        <TestoDaStudiare>
          <p>
            Question {numero} of {gioco.totale}
            {diChi}
          </p>
          <h3>{domanda.testo}</h3>
          <div className="stanza-risposte">
            {domanda.scelte.map((scelta, posizione) => (
              <button
                key={posizione}
                type="button"
                className={esito !== null && esito.giusta === posizione ? 'bottone giusta' : 'bottone chiaro'}
                disabled={risposto || esito !== null}
                onClick={() => rispondi(posizione)}
              >
                {scelta}
                {comeAndata(posizione)}
              </button>
            ))}
          </div>
          <p role="status">
            {esito === null && risposto && 'Answer locked. '}
            {esito === null && gioco.hanno_risposto.length + ' of ' + stato.persone.length + ' answered'}
            {esito !== null && esito.spiegazione}
          </p>
        </TestoDaStudiare>
      )}
      {aSquadre && (
        <p className="stanza-punteggio">
          Team A {gioco.punti_squadre.A} : {gioco.punti_squadre.B} Team B
        </p>
      )}
      <ol className="stanza-persone">
        {classifica.map((persona) => {
          const squadra = gioco.squadre[persona.id]
          const altra = squadra === 'A' ? 'B' : 'A'
          const sposta = { azione: 'squadra', id_utente: persona.id, squadra: altra }
          return (
            <li key={persona.id}>
              <p>
                <strong>{persona.soprannome}</strong>{' '}
                {aSquadre ? 'Team ' + squadra : puntiDi(persona) + ' points'}
              </p>
              {aSquadre && ferma && guido && (
                <button
                  type="button"
                  className="bottone chiaro piccolo"
                  onClick={() => stanza.invia('gioco', sposta)}
                >
                  Move to team {altra}
                </button>
              )}
            </li>
          )
        })}
      </ol>
    </div>
  )
}

type VotoCarta = 'again' | 'hard' | 'good' | 'easy'
const VOTI: { voto: VotoCarta; nome: string }[] = [
  { voto: 'again', nome: 'Forgot it' },
  { voto: 'hard', nome: 'Hard' },
  { voto: 'good', nome: 'Good' },
  { voto: 'easy', nome: 'Easy' },
]

function PannelloCarte({
  stanza,
  stato,
  io,
  ioPersona,
  gioco,
  prova,
}: Comune & { gioco: GiocoCarte; prova: Prova }) {
  const { carta } = gioco
  const ferma = staFerma(stato)
  const girata = gioco.hanno_girato.includes(io)

  function vota(voto: VotoCarta) {
    stanza.invia('gioco', { azione: 'voto', voto })
    votaCarta(carta!.id, voto).catch(() => {
      // la carta è di un altro: conta per il gruppo, non per il mio ripasso
    })
  }

  return (
    <div className="stanza-studio">
      {ferma && ioPersona.ruolo !== 'student' && <Prepara stanza={stanza} conQuiz={false} prova={prova} />}
      {ferma && <p>{gioco.totale === 0 ? 'No cards yet.' : gioco.totale + ' cards ready.'}</p>}
      {carta !== null && (
        <TestoDaStudiare>
          <p>
            Card {gioco.numero} of {gioco.totale}
          </p>
          <div className="stanza-carta" role="status">
            <h3>{carta.fronte}</h3>
            {carta.retro !== null && <p>{carta.retro}</p>}
          </div>
          {carta.retro === null && (
            <button
              type="button"
              className="bottone sole"
              disabled={girata}
              onClick={() => stanza.invia('gioco', { azione: 'gira' })}
            >
              {girata ? 'Waiting for the others…' : 'Flip'}
            </button>
          )}
          {carta.retro !== null && (
            <div className="stanza-voti" role="group" aria-label="How well did you know it?">
              {VOTI.map(({ voto, nome }) => (
                <button
                  key={voto}
                  type="button"
                  className="bottone chiaro"
                  disabled={gioco.hanno_votato.includes(io)}
                  onClick={() => vota(voto)}
                >
                  {nome}
                </button>
              ))}
            </div>
          )}
        </TestoDaStudiare>
      )}
    </div>
  )
}

function PannelloSpiega({ stanza, stato, io, gioco }: Comune & { gioco: GiocoSpiega }) {
  const [argomento, setArgomento] = useState(gioco.argomenti[io] ?? '')
  const prossimi = []
  for (const id of gioco.prossimi) {
    prossimi.push(nomeDi(stato, id))
  }
  let titolo = ''
  if (gioco.chi !== null) {
    titolo = gioco.chi === io ? 'You are explaining' : nomeDi(stato, gioco.chi) + ' is explaining'
    if (gioco.argomenti[gioco.chi] !== undefined) {
      titolo = titolo + ': ' + gioco.argomenti[gioco.chi]
    }
  }
  return (
    <div className="stanza-studio">
      {titolo !== '' && <h3>{titolo}</h3>}
      {prossimi.length > 0 && <p>Next: {prossimi.join(', ')}</p>}
      <form
        className="campo riga-codice"
        onSubmit={(evento) => {
          evento.preventDefault()
          stanza.invia('gioco', { azione: 'argomento', testo: argomento })
        }}
      >
        <input
          aria-label="What will you explain?"
          placeholder="What will you explain?"
          value={argomento}
          maxLength={120}
          onChange={(evento) => setArgomento(evento.target.value)}
        />
        <button type="submit" className="bottone">
          {gioco.argomenti[io] === undefined ? 'Save topic' : 'Change topic'}
        </button>
      </form>
      <ul className="stanza-persone">
        {Object.keys(gioco.argomenti).map((id) => (
          <li key={id}>
            <p>
              <strong>{nomeDi(stato, id)}</strong> {gioco.argomenti[id]}
            </p>
          </li>
        ))}
      </ul>
    </div>
  )
}

interface Numero {
  campo: 'minuti' | 'minuti_riposo' | 'giri' | 'secondi_domanda' | 'minuti_spiega' | 'minuti_domande'
  nome: string
  minimo: number
  massimo: number
  normale: number
}

// I numeri che si possono scegliere in ogni modalità: limiti e valori di partenza sono quelli del server
const SECONDI_DOMANDA: Numero = {
  campo: 'secondi_domanda',
  nome: 'Seconds per question',
  minimo: 15,
  massimo: 180,
  normale: 30,
}
const NUMERI: Partial<Record<Modalita, Numero[]>> = {
  sprint: [{ campo: 'minuti', nome: 'Minutes', minimo: 1, massimo: 180, normale: 15 }],
  pomodoro: [
    { campo: 'minuti', nome: 'Focus minutes', minimo: 1, massimo: 180, normale: 25 },
    { campo: 'minuti_riposo', nome: 'Break minutes', minimo: 1, massimo: 60, normale: 5 },
    { campo: 'giri', nome: 'Rounds', minimo: 1, massimo: 12, normale: 4 },
  ],
  quiz_round: [SECONDI_DOMANDA],
  team_battle: [SECONDI_DOMANDA],
  teach_it: [
    { campo: 'minuti_spiega', nome: 'Minutes to explain', minimo: 1, massimo: 30, normale: 5 },
    { campo: 'minuti_domande', nome: 'Minutes for questions', minimo: 1, massimo: 30, normale: 3 },
  ],
}

/** Il gruppo resta insieme e cambia modo di studiare. La scelta con la grafica di ogni luogo la fa la home. */
function CambiaModalita(proprieta: { stanza: StanzaAperta; stato: StatoStanza; prova: Prova }) {
  const { stanza, stato, prova } = proprieta
  const [modalita, setModalita] = useState<Modalita>(stato.modalita)
  const [impostazioni, setImpostazioni] = useState<ImpostazioniStanza>(stato.impostazioni)
  const [esami, setEsami] = useState<Esame[]>([])
  const conEsame = modalita === 'exam_sim'

  useEffect(() => {
    if (conEsame) {
      prova(async () => setEsami(await leggiEsami()))
    }
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [conEsame])

  function cambia(modifica: ImpostazioniStanza) {
    setImpostazioni({ ...impostazioni, ...modifica })
  }

  function scegli(nuova: Modalita) {
    setModalita(nuova)
    setImpostazioni({}) // i 25 minuti di una modalità non c'entrano con quelli di un'altra
  }

  return (
    <details>
      <summary>Change study mode</summary>
      <form
        className="stanza-studio"
        onSubmit={(evento) => {
          evento.preventDefault()
          stanza.invia('modalita', { modalita, impostazioni })
        }}
      >
        <label className="campo">
          <span>Mode</span>
          <select value={modalita} onChange={(evento) => scegli(evento.target.value as Modalita)}>
            {(Object.keys(NOMI_MODALITA) as Modalita[]).map((chiave) => (
              <option key={chiave} value={chiave}>
                {NOMI_MODALITA[chiave]}
              </option>
            ))}
          </select>
        </label>
        {(NUMERI[modalita] ?? []).map(({ campo, nome, minimo, massimo, normale }) => (
          <label key={modalita + campo} className="campo">
            <span>{nome}</span>
            <input
              type="number"
              min={minimo}
              max={massimo}
              required
              defaultValue={impostazioni[campo] ?? normale}
              onChange={(evento) => cambia({ [campo]: evento.target.valueAsNumber })}
            />
          </label>
        ))}
        {conEsame && (
          <>
            <label className="campo">
              <span>Exam</span>
              <select
                value={impostazioni.esame ?? 'sat'}
                onChange={(evento) => cambia({ esame: evento.target.value })}
              >
                {esami.map((esame) => (
                  <option key={esame.id} value={esame.id}>
                    {esame.nome}
                  </option>
                ))}
              </select>
            </label>
            <label className="campo">
              <span>Extra time</span>
              <select
                value={impostazioni.tempo_extra ?? '1'}
                onChange={(evento) => cambia({ tempo_extra: evento.target.value as '1' | '1.5' | '2' })}
              >
                <option value="1">Standard</option>
                <option value="1.5">Time and a half</option>
                <option value="2">Double time</option>
              </select>
            </label>
            <label className="fila stanza-spunta">
              <input
                type="checkbox"
                checked={impostazioni.pause_libere ?? false}
                onChange={(evento) => cambia({ pause_libere: evento.target.checked })}
              />
              Breaks as needed
            </label>
          </>
        )}
        <button type="submit" className="bottone">
          Switch
        </button>
      </form>
    </details>
  )
}

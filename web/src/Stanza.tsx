// La schermata di studio: tutto quello che si può fare dentro una stanza, da tastiera e dal telefono.
// I dati e i comandi arrivano da useStanza e useSessione (stanza.ts): qui si decide solo cosa mostrare e a chi.
// L'aspetto, in fondo al file, è provvisorio e usa i colori di index.css.
import { Component, Suspense, useEffect, useRef, useState } from 'react'
import type { ChangeEvent, FormEvent, ReactNode } from 'react'
import { Canvas } from '@react-three/fiber'
import { NeutralToneMapping } from 'three'
import {
  apriMazzo,
  ErroreServer,
  FOGLIO_SCHERMO,
  invitaInStanza,
  leggiAmici,
  leggiDocumenti,
  leggiEsami,
  leggiGruppi,
  leggiMateriali,
  leggiMazzi,
  leggiStanza,
  votaCarta,
} from './api.ts'
import type {
  Documento,
  Esame,
  EsitoSessione,
  GiocoCarte,
  GiocoQuiz,
  GiocoSpiega,
  ImpostazioniStanza,
  Mazzo,
  Modalita,
  Permesso,
  PersonaStanza,
  RiassuntoStanza,
  StatoStanza,
} from './api.ts'
import { Aula } from './Aula.tsx'
import type { Presente } from './Aula.tsx'
import type { Gesto, InMano, ProprietaAvatar } from './Avatar3D.tsx'
import Lavagna from './Lavagna.tsx'
import { useLavagna } from './lavagna3d.ts'
import { Luogo3D } from './Luogo3D.tsx'
import { suona } from './chiamate.ts'
import { NOMI_MODALITA } from './modalita.ts'
import {
  leggiFoto,
  rimpicciolisci,
  secondiPassati,
  secondiRimasti,
  useSessione,
  useStanza,
} from './stanza.ts'
import type { Reazione, StanzaAperta } from './stanza.ts'

type Sessione = ReturnType<typeof useSessione>

const POSTI = 6
const LUOGHI_PRONTI: string[] = [] // gli id dei luoghi con il modello in public/modelli/luogo_<id>.glb
const DURATA_AVVISO = 7000 // millisecondi
const PAUSA_CI_SEI = 60_000 // il suono di "Still here?" si ripete: chi studia su carta può non sentire il primo
const MINUTI_OPEN_ROOM = 5 // sotto non conta: lo decide il server, qui si scrive soltanto
const MASSIMO_DOMANDE = 50 // quante domande, o carte, accetta il server
const LATO_SFONDO = 1600 // pixel
const CARATTERI_SFONDO = 400_000 // il limite del server

const NOTE_CI_SEI = [659, 880] // hertz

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

const NOMI_OGGETTI: Record<string, string> = {
  tappeto: 'rug',
  lampada: 'lamp',
  pianta: 'plant',
  poster: 'poster',
  libreria: 'bookshelf',
  pouf: 'pouf',
  orologio: 'clock',
  lucine: 'string lights',
  mappamondo: 'globe',
  coperta: 'blanket',
  giradischi: 'record player',
  acquario: 'fish tank',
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

function nomiOggetti(oggetti: string[]): string {
  return oggetti.map((id) => NOMI_OGGETTI[id] ?? id).join(', ')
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

/** Pulsanti tra cui uno solo è scelto: le viste della stanza e i pannelli di lato. */
function Scelte<Valore extends string>(proprieta: {
  titolo: string
  voci: Voce<Valore>[]
  scelta: Valore
  suScelta: (valore: Valore) => void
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
    </div>
  )
}

/** Un file dal computer o dalla galleria del telefono, che si apre anche con la tastiera. */
function SceltaFile(proprieta: {
  nome: string
  tipi: string
  spento?: boolean
  suFile: (file: File) => void
}) {
  function suCambio(evento: ChangeEvent<HTMLInputElement>) {
    const file = evento.target.files![0]
    if (file !== undefined) {
      proprieta.suFile(file)
    }
    evento.target.value = '' // così si può scegliere di nuovo lo stesso
  }
  return (
    <label className="stanza-file">
      {proprieta.nome}
      <input type="file" accept={proprieta.tipi} disabled={proprieta.spento} onChange={suCambio} />
    </label>
  )
}

// ---------- Prima di entrare ----------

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
      <div className="stanza-porta">
        <style>{STILE}</style>
        <p role="status">{errore === '' ? 'Looking for the room…' : errore}</p>
        <button type="button" onClick={suAnnulla}>
          Back
        </button>
      </div>
    )
  }

  const { riassunto } = letta
  const dentro = []
  for (const persona of riassunto.persone) {
    dentro.push(persona.soprannome)
  }
  return (
    <div className="stanza-porta">
      <style>{STILE}</style>
      <h1>{riassunto.nome}</h1>
      <p>
        {NOMI_MODALITA[riassunto.modalita]}. {FRASI_MODALITA[riassunto.modalita]}
      </p>
      <p>{dentro.length === 0 ? 'Nobody is inside right now.' : 'Inside: ' + dentro.join(', ')}</p>
      {riassunto.posti_liberi === 0 && <p>This room is full.</p>}
      <div className="stanza-fila">
        <button type="button" autoFocus disabled={riassunto.posti_liberi === 0} onClick={suEntra}>
          Join room
        </button>
        <button type="button" onClick={suAnnulla}>
          Not now
        </button>
      </div>
    </div>
  )
}

// ---------- La stanza ----------

type Palco = 'luogo' | 'lavagna' | 'schermo'
type Pannello = 'persone' | 'chat' | 'studio' | 'chiama'
type Cassetto = 'mostra' | 'reagisci'

/** Quello che serve a quasi tutti i pezzi della schermata. */
interface Comune {
  stanza: StanzaAperta
  stato: StatoStanza
  io: string // id di chi usa questo sito
  ioPersona: PersonaStanza
}

type Prova = (azione: () => Promise<unknown>) => void

interface ProprietaStanza {
  codice: string
  io: string
  idCorso?: string // la materia che sta studiando: è di ciascuno, non della stanza
  subitoInVoce?: boolean // chi risponde a una chiamata vuole già parlare
  chiama?: string[] // id di chi far squillare appena entrati: da fuori il server non lo permette
  suUscita: (esito: EsitoSessione | null) => void // con le monete guadagnate, se ha studiato
}

export default function Stanza(proprieta: ProprietaStanza) {
  const { codice, io, idCorso, subitoInVoce = false, chiama = [], suUscita } = proprieta
  const stanza = useStanza(codice, io)
  const sessione = useSessione(stanza, io, idCorso)
  const [palco, setPalco] = useState<Palco>('luogo')
  const [pannello, setPannello] = useState<Pannello>(chiama.length > 0 ? 'chiama' : 'persone')
  const [cassetto, setCassetto] = useState<Cassetto | null>(null)
  const [problema, setProblema] = useState('')
  const [chatLetta, setChatLetta] = useState(0)
  const [esco, setEsco] = useState(false)
  const [schermoVisto, setSchermoVisto] = useState<string | null>(null)
  const [posti, setPosti] = useState<(string | null)[]>(new Array(POSTI).fill(null)) // chi siede dove
  const giaInVoce = useRef(false)
  const giaChiamati = useRef(false)
  const { stato, chiamata, ioPersona, schermoDi, collegamento } = stanza

  // Uno schermo condiviso si apre da solo per chi guarda, e quando finisce si torna al luogo
  if (schermoDi !== schermoVisto) {
    setSchermoVisto(schermoDi)
    if (schermoDi !== null && schermoDi !== io) {
      setPalco('schermo')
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
    if (chiama.length > 0 && !giaChiamati.current && collegamento === 'collegato') {
      giaChiamati.current = true
      prova(() => invitaInStanza(codice, chiama))
    }
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [collegamento])

  function apriPannello(nuovo: Pannello) {
    if (pannello === 'chat') {
      setChatLetta(stanza.chat.length)
    }
    setPannello(nuovo)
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
    suUscita(esito)
  }

  if (collegamento === 'rifiutato' || stato === null || ioPersona === null || chiamata === null) {
    const fuori = collegamento === 'rifiutato'
    const motivo = stanza.avviso === null ? "You can't enter this room." : stanza.avviso.messaggio
    return (
      <div className="stanza-porta">
        <style>{STILE}</style>
        <p role="status">{fuori ? motivo : 'Joining the room… The first time it can take a minute.'}</p>
        <button type="button" onClick={esci}>
          Back
        </button>
      </div>
    )
  }

  const postiNuovi = assegnaPosti(posti, stato.persone)
  if (postiNuovi.join() !== posti.join()) {
    setPosti(postiNuovi)
  }

  const viste: Voce<Palco>[] = [
    { valore: 'luogo', nome: 'Room' },
    { valore: 'lavagna', nome: 'Board' },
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

  return (
    <div className="stanza">
      <style>{STILE}</style>

      <header className="stanza-testata">
        <h1>{stato.nome}</h1>
        <Orologio stato={stato} scarto={stanza.scarto} />
        <button type="button" disabled={esco} onClick={esci}>
          Leave room
        </button>
      </header>

      <Avvisi {...comune} problema={problema} suChiudi={() => setProblema('')} />

      <main className="stanza-corpo">
        <section className="stanza-palco" aria-label="View">
          <Scelte titolo="View" voci={viste} scelta={palco} suScelta={setPalco} />
          {palco === 'luogo' && <Scena {...comune} posti={posti} suInvita={() => apriPannello('chiama')} />}
          {palco !== 'luogo' && <Foglio {...comune} suSchermo={palco === 'schermo'} prova={prova} />}
        </section>

        <section className="stanza-lato" aria-label="Panel">
          <Scelte titolo="Panel" voci={pannelli} scelta={pannello} suScelta={apriPannello} />
          <div className="stanza-pannello">
            {pannello === 'persone' && <Persone {...comune} />}
            {pannello === 'chat' && <Chat {...comune} />}
            {pannello === 'studio' && <Studio {...comune} sessione={sessione} prova={prova} />}
            {pannello === 'chiama' && <Chiama {...comune} prova={prova} />}
          </div>
        </section>
      </main>

      <footer className="stanza-comandi">
        {cassetto === 'reagisci' && <Reazioni stanza={stanza} />}
        {cassetto === 'mostra' && <Mostra {...comune} prova={prova} suFatto={() => setCassetto(null)} />}
        <Comandi {...comune} cassetto={cassetto} suCassetto={setCassetto} prova={prova} />
      </footer>

      {ioPersona.rispondi_entro !== null && chiamata.stato === 'accesa' && (
        <AncoraQui
          entro={ioPersona.rispondi_entro}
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
  const { timer, modalita } = stato
  if (modalita === 'libera') {
    return null
  }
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

interface ProprietaAvvisi extends Comune {
  problema: string
  suChiudi: () => void
}

/** Quello che va saputo subito: richieste da decidere, a chi tocca parlare, rete caduta, errori. */
function Avvisi({ stanza, stato, io, ioPersona, problema, suChiudi }: ProprietaAvvisi) {
  const { avviso, schermoDi, chiamata } = stanza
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
          <p className="stanza-avviso">Connection lost. Getting you back in, your seat is saved.</p>
        )}
        {stato.turno !== null && stato.turno !== io && (
          <p className="stanza-avviso">{nomeDi(stato, stato.turno)} has the floor.</p>
        )}
        {staccato && (
          <p className="stanza-avviso">
            You left the call because “Still here?” got no answer. You are still in the room.
          </p>
        )}
      </div>
      {stato.turno === io && (
        <div className="stanza-avviso">
          <p role="status">You have the floor.</p>
          <button type="button" onClick={() => stanza.invia('passa_turno', { id_utente: null })}>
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
              onClick={() => stanza.invia('rispondi_permesso', { id_utente, cosa, concesso: true })}
            >
              Allow
            </button>
            <button
              type="button"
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
            <button type="button" onClick={suChiudi}>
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

/** Ogni 45 minuti di chiamata il server chiede se c'è ancora qualcuno: i minuti di voce gratis sono contati. */
function AncoraQui(proprieta: { entro: string; scarto: number; suRisposta: () => void }) {
  const finestra = useRef<HTMLDialogElement>(null)
  useSecondi()

  useEffect(() => {
    const aperta = finestra.current!
    aperta.showModal()
    suona(NOTE_CI_SEI)
    const richiamo = setInterval(() => suona(NOTE_CI_SEI), PAUSA_CI_SEI)
    return () => {
      clearInterval(richiamo)
      aperta.close()
    }
  }, [])

  const mancano = secondiFinoA(proprieta.entro, proprieta.scarto)
  return (
    <dialog
      ref={finestra}
      className="stanza-finestra"
      aria-labelledby="ancora-qui"
      onCancel={(evento) => {
        evento.preventDefault() // anche chi preme Esc è qui
        proprieta.suRisposta()
      }}
    >
      <h2 id="ancora-qui">Still here?</h2>
      <p>Free call minutes are limited, so we check now and then.</p>
      <p>
        The call closes for you in <strong>{orologio(mancano)}</strong>. You stay in the room.
      </p>
      <button type="button" autoFocus onClick={proprieta.suRisposta}>
        I'm here
      </button>
    </dialog>
  )
}

// ---------- Il luogo in 3D ----------

/** Se il luogo non si carica, o il computer non sa disegnare in 3D, il resto della stanza continua. */
class SenzaScena extends Component<{ children: ReactNode }> {
  state = { rotta: false }

  static getDerivedStateFromError() {
    return { rotta: true }
  }

  render() {
    if (this.state.rotta) {
      return <p className="stanza-vuoto">The 3D room can't be shown here. Everything else works.</p>
    }
    return this.props.children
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

interface ProprietaScena extends Comune {
  posti: (string | null)[]
  suInvita: () => void
}

/** Il luogo in 3D se il suo modello c'è già, altrimenti la foto con le persone sui cuscini. */
function Scena(proprieta: ProprietaScena) {
  if (LUOGHI_PRONTI.includes(proprieta.stato.luogo)) {
    return <NelLuogo {...proprieta} />
  }
  return <SuiCuscini {...proprieta} />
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
    mano: persona.mano_alzata,
    gesto: gestoDi(stanza.reazioni, persona.id),
    inMano: cosaHaInMano(stanza, persona),
    volume: () => stanza.chiamata!.volume(persona.id),
  }
}

function SuiCuscini({ stanza, stato, io, posti, suInvita }: ProprietaScena) {
  const persone: Presente[] = []
  for (const id of posti) {
    const persona = trovaPersona(stato, id)
    if (persona === null) {
      continue
    }
    let dice
    for (const reazione of stanza.reazioni) {
      if (reazione.da === persona.id) {
        dice = REAZIONI[reazione.nome]?.testo ?? reazione.nome
      }
    }
    persone.push({
      ...comeAvatar(stanza, persona),
      id: persona.id,
      nome: persona.id === io ? 'You' : persona.soprannome,
      seduto: persona.id !== chiSpiegaAdesso(stato),
      dice,
    })
  }
  let libero
  if (persone.length < POSTI) {
    libero = (
      <button type="button" className="aula-invita" onClick={suInvita}>
        Call a friend
      </button>
    )
  }
  return (
    <div className="stanza-scena">
      <SenzaScena>
        <Aula luogo={stato.luogo} persone={persone} libero={libero} />
      </SenzaScena>
    </div>
  )
}

function NelLuogo({ stanza, stato, posti }: ProprietaScena) {
  const lavagna = useLavagna(stanza.tratti, stato.foglio, useImmagine(stanza.sfondo))
  const chiSpiega = chiSpiegaAdesso(stato)
  const sedute: (ProprietaAvatar | null)[] = []
  const nomi = []
  let spiega = null
  for (let posto = 0; posto < posti.length; posto++) {
    const persona = trovaPersona(stato, posti[posto])
    if (persona === null) {
      sedute.push(null)
      continue
    }
    nomi.push(persona.soprannome)
    if (persona.id === chiSpiega) {
      spiega = posto
    }
    sedute.push(comeAvatar(stanza, persona))
  }

  return (
    <div className="stanza-scena">
      <div className="stanza-tela" role="img" aria-label={'3D room with ' + nomi.join(', ')}>
        <SenzaScena key={stato.luogo}>
          <Canvas shadows="percentage" dpr={[1, 1.5]} gl={{ toneMapping: NeutralToneMapping }}>
            <Suspense fallback={null}>
              <Luogo3D
                quale={stato.luogo}
                persone={sedute}
                spiega={spiega}
                lavagna={lavagna}
                schermo={stanza.chiamata!.schermo}
              />
            </Suspense>
          </Canvas>
        </SenzaScena>
      </div>
      <div className="stanza-reazioni" role="log" aria-label="Reactions">
        {stanza.reazioni.map((reazione) => (
          <p key={reazione.numero}>
            {nomeDi(stato, reazione.da)}: {REAZIONI[reazione.nome]?.testo ?? reazione.nome}
          </p>
        ))}
      </div>
    </div>
  )
}

// ---------- Lavagna e schermo condiviso ----------

interface ProprietaFoglio extends Comune {
  suSchermo: boolean // si scrive sopra lo schermo di qualcuno, invece che sulla lavagna
  prova: Prova
}

function Foglio({ stanza, stato, io, ioPersona, suSchermo, prova }: ProprietaFoglio) {
  const permesso: Permesso = suSchermo ? 'scrivi_su_schermo' : 'lavagna'
  const foglio = suSchermo ? FOGLIO_SCHERMO : stato.foglio
  const posso = stanza.posso(permesso)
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
        suFoglio={stanza.posso('lavagna') ? voltaPagina : undefined}
        tratti={stanza.tratti}
        io={io}
        nomi={nomi}
        sfondo={stanza.sfondo ?? undefined}
        schermo={suSchermo ? schermo! : undefined}
        puoScrivere={posso}
        motivo={chiesto ? 'You asked to write. Waiting for an answer.' : 'You can look, but not write yet.'}
        suTratto={stanza.scrivi}
        suCancella={stanza.cancella}
      />
      <div className="stanza-fila">
        {!posso && (
          <button
            type="button"
            disabled={chiesto}
            onClick={() => stanza.invia('chiedi_permesso', { cosa: permesso })}
          >
            {chiesto ? 'Asked' : 'Ask to write'}
          </button>
        )}
        {posso && !suSchermo && (
          <SceltaFile
            nome="Picture on this page"
            tipi="image/*"
            suFile={(file) => prova(() => mettiSfondo(file))}
          />
        )}
        {posso && !suSchermo && stanza.sfondo !== null && (
          <button type="button" onClick={() => stanza.invia('foglio', { foglio, sfondo: null })}>
            Remove picture
          </button>
        )}
        {decidoIo && (
          <button type="button" onClick={() => confirm('Erase everything here?') && stanza.pulisci(foglio)}>
            Erase all
          </button>
        )}
      </div>
    </div>
  )
}

// ---------- Persone ----------

const NOMI_RUOLI = { host: 'Host', teacher: 'Teacher', student: '' }

function Persone({ stanza, stato, io, ioPersona }: Comune) {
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
    <ul className="stanza-persone">
      {inFila.map((persona) => (
        <li key={persona.id}>
          <p>
            <strong>{persona.soprannome}</strong>
            {persona.id === io && ' (you)'} <small>{descriviPersona(stato, persona)}</small>
          </p>
          {persona.in_chiamata && <Livello misura={() => stanza.chiamata!.volume(persona.id)} />}
          {persona.id !== io && (
            <Gestisci stanza={stanza} stato={stato} io={io} ioPersona={ioPersona} persona={persona} />
          )}
        </li>
      ))}
    </ul>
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
      <summary>Options for {soprannome}</summary>
      <div className="stanza-fila">
        {azioni.map((azione) => (
          <button key={azione.nome} type="button" onClick={azione.fai}>
            {azione.nome}
          </button>
        ))}
      </div>
    </details>
  )
}

// ---------- Chat ----------

function Chat({ stanza, stato }: Comune) {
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
          <p key={riga.numero}>
            <strong>{nomeDi(stato, riga.da)}:</strong> {riga.testo}
          </p>
        ))}
      </div>
      {perso && <p role="alert">Not sent: you are offline. Try again in a moment.</p>}
      <form onSubmit={manda} className="stanza-fila">
        <input
          aria-label="Message"
          placeholder={zitti ? 'Chat opens again at the next break' : 'Message'}
          value={testo}
          maxLength={500}
          disabled={zitti}
          onChange={(evento) => setTesto(evento.target.value)}
        />
        <button type="submit" disabled={zitti}>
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
    <div>
      <p>
        Room code: <strong>{stato.codice}</strong>{' '}
        <button type="button" onClick={() => prova(() => navigator.clipboard.writeText(stato.codice))}>
          Copy code
        </button>
      </p>
      {amici === null && <p>Loading…</p>}
      {amici !== null && amici.length === 0 && <p>Add some friends first, or share the code.</p>}
      <ul className="stanza-persone">
        {amici !== null &&
          amici.map((amico) => (
            <li key={amico.id}>
              <p>
                <strong>{amico.soprannome}</strong> <small role="status">{comeVa(amico.id)}</small>
              </p>
              {trovaPersona(stato, amico.id) === null && (
                <button
                  type="button"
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
    <div className="stanza-fila" role="group" aria-label="Controls">
      {chiamata.stato === 'assente' && <span>Voice is off in this room</span>}
      {chiamata.stato === 'spenta' && (
        <button type="button" onClick={stanza.entraInVoce}>
          Join call{quanti}
        </button>
      )}
      {chiamata.stato === 'persa' && (
        <button type="button" onClick={stanza.entraInVoce}>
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
          {chiamata.microfono ? 'Mic on' : 'Mic off'}
        </button>
      )}
      {chiamata.stato === 'accesa' && (
        <button type="button" onClick={() => chiamata.spegni()}>
          Leave call
        </button>
      )}
      {chiamata.stato === 'accesa' && chiamata.audioBloccato && (
        <button type="button" onClick={() => chiamata.sbloccaAudio()}>
          Tap to hear the others
        </button>
      )}
      <button
        type="button"
        aria-pressed={ioPersona.mano_alzata}
        onClick={() => stanza.invia('mano', { alzata: !ioPersona.mano_alzata })}
      >
        {ioPersona.mano_alzata ? 'Lower hand' : 'Raise hand'}
      </button>
      <button type="button" aria-expanded={cassetto === 'reagisci'} onClick={() => apri('reagisci')}>
        React
      </button>
      <button type="button" aria-expanded={cassetto === 'mostra'} onClick={() => apri('mostra')}>
        Show
      </button>
    </div>
  )
}

function Reazioni({ stanza }: { stanza: StanzaAperta }) {
  return (
    <div className="stanza-fila" role="group" aria-label="Reactions">
      {Object.keys(REAZIONI).map((nome) => (
        <button key={nome} type="button" onClick={() => stanza.reagisci(nome)}>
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
    <div className="stanza-cassetto" role="group" aria-label="Show something">
      <form
        className="stanza-fila"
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
        <button type="submit">Hold it up</button>
      </form>
      <div className="stanza-fila">
        <SceltaFile
          nome="Photo"
          tipi="image/*"
          suFile={(file) => mostra(async () => stanza.mostraFoto(await leggiFoto(file)))}
        />
        <button type="button" disabled={!inVoce} onClick={() => mostra(() => stanza.mostraVideo(null))}>
          Live camera
        </button>
        <SceltaFile
          nome="Video from this device"
          tipi="video/*"
          spento={!inVoce}
          suFile={(file) => mostra(() => stanza.mostraVideo(file))}
        />
        {siPuoCondividere && stanza.posso('schermo') && (
          <button type="button" disabled={!inVoce} onClick={() => mostra(stanza.condividiSchermo)}>
            Share screen
          </button>
        )}
        {siPuoCondividere && !stanza.posso('schermo') && (
          <button type="button" onClick={() => stanza.invia('chiedi_permesso', { cosa: 'schermo' })}>
            Ask to share your screen
          </button>
        )}
        {ioPersona.mostra !== null && (
          <button type="button" onClick={() => mostra(stanza.mettiVia)}>
            Put it away
          </button>
        )}
      </div>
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
  const inScena = stato.stanza_mese // finché non ci sono i modelli 3D gli oggetti si leggono e basta

  return (
    <div className="stanza-studio">
      <h2>{NOMI_MODALITA[stato.modalita]}</h2>
      <p>{FRASI_MODALITA[stato.modalita]}</p>
      {!libera && <ComandiTimer {...comune} />}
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
      {libera && sessione.minuti < MINUTI_OPEN_ROOM && (
        <p>Stay {MINUTI_OPEN_ROOM} minutes and it counts for your streak and coins.</p>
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
      <button type="button" onClick={() => manda('avvia')}>
        {timer.fase === 'fine' ? 'Start again' : 'Start'}
      </button>
    )
  }
  const siFerma = modalita !== 'exam_sim' || impostazioni.pause_libere === true
  return (
    <div className="stanza-fila">
      {siFerma && (
        <button type="button" onClick={() => manda(timer.in_pausa ? 'avvia' : 'pausa')}>
          {timer.in_pausa ? 'Resume' : 'Pause'}
        </button>
      )}
      <button type="button" onClick={() => manda('salta')}>
        {modalita === 'flow' ? 'Finish' : 'Skip ahead'}
      </button>
    </div>
  )
}

export function Guadagno({ esito }: { esito: EsitoSessione }) {
  // zero monete dopo tanti minuti vuol dire un'altra cosa: per oggi si è già preso il massimo
  if (esito.monete === 0 && esito.minuti < MINUTI_OPEN_ROOM) {
    return <p role="status">That was too short to count. Next time stay a little longer!</p>
  }
  return (
    <p role="status">
      Done! {esito.minuti} minutes, +{esito.monete} coins. Your streak: {esito.streak}.
      {esito.oggetti_stanza.length > 0 && ' New in your own room: ' + nomiOggetti(esito.oggetti_stanza) + '.'}
    </p>
  )
}

function Riepilogo({ sessione, prova }: { sessione: Sessione; prova: Prova }) {
  const [nota, setNota] = useState('')
  const [niente, setNiente] = useState(false)
  const { esito, pronta } = sessione

  if (esito !== null) {
    return <Guadagno esito={esito} />
  }
  if (niente) {
    return <p role="status">You joined at the very end: nothing to collect this time.</p>
  }
  return (
    <form
      onSubmit={(evento) => {
        evento.preventDefault()
        prova(async () => setNiente((await sessione.concludi(nota)) === null))
      }}
    >
      <label>
        What will you remember? (optional)
        <textarea value={nota} maxLength={500} onChange={(evento) => setNota(evento.target.value)} />
      </label>
      <button type="submit" disabled={!pronta}>
        {pronta ? 'Collect coins' : 'Counting…'}
      </button>
    </form>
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
    <form className="stanza-fila" onSubmit={usa}>
      <label>
        Play with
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
      <button type="submit">Use it</button>
    </form>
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
    <div>
      {ferma && guido && <Prepara stanza={stanza} conQuiz prova={prova} />}
      {ferma && <p>{gioco.totale === 0 ? 'No questions yet.' : gioco.totale + ' questions ready.'}</p>}
      {domanda !== null && (
        <div>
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
                className={esito !== null && esito.giusta === posizione ? 'stanza-giusta' : ''}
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
        </div>
      )}
      {aSquadre && (
        <p>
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
                <button type="button" onClick={() => stanza.invia('gioco', sposta)}>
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
    <div>
      {ferma && ioPersona.ruolo !== 'student' && <Prepara stanza={stanza} conQuiz={false} prova={prova} />}
      {ferma && <p>{gioco.totale === 0 ? 'No cards yet.' : gioco.totale + ' cards ready.'}</p>}
      {carta !== null && (
        <div>
          <p>
            Card {gioco.numero} of {gioco.totale}
          </p>
          <div className="stanza-carta" role="status">
            <h3>{carta.fronte}</h3>
            {carta.retro !== null && <p>{carta.retro}</p>}
          </div>
          {carta.retro === null && (
            <button type="button" disabled={girata} onClick={() => stanza.invia('gioco', { azione: 'gira' })}>
              {girata ? 'Waiting for the others…' : 'Flip'}
            </button>
          )}
          {carta.retro !== null && (
            <div className="stanza-fila" role="group" aria-label="How well did you know it?">
              {VOTI.map(({ voto, nome }) => (
                <button
                  key={voto}
                  type="button"
                  disabled={gioco.hanno_votato.includes(io)}
                  onClick={() => vota(voto)}
                >
                  {nome}
                </button>
              ))}
            </div>
          )}
        </div>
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
    <div>
      {titolo !== '' && <h3>{titolo}</h3>}
      {prossimi.length > 0 && <p>Next: {prossimi.join(', ')}</p>}
      <form
        className="stanza-fila"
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
        <button type="submit">{gioco.argomenti[io] === undefined ? 'Save topic' : 'Change topic'}</button>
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
        className="stanza-cassetto"
        onSubmit={(evento) => {
          evento.preventDefault()
          stanza.invia('modalita', { modalita, impostazioni })
        }}
      >
        <label>
          Mode
          <select value={modalita} onChange={(evento) => scegli(evento.target.value as Modalita)}>
            {(Object.keys(NOMI_MODALITA) as Modalita[]).map((chiave) => (
              <option key={chiave} value={chiave}>
                {NOMI_MODALITA[chiave]}
              </option>
            ))}
          </select>
        </label>
        {(NUMERI[modalita] ?? []).map(({ campo, nome, minimo, massimo, normale }) => (
          <label key={modalita + campo}>
            {nome}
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
            <label>
              Exam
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
            <label>
              Extra time
              <select
                value={impostazioni.tempo_extra ?? '1'}
                onChange={(evento) => cambia({ tempo_extra: evento.target.value as '1' | '1.5' | '2' })}
              >
                <option value="1">Standard</option>
                <option value="1.5">Time and a half</option>
                <option value="2">Double time</option>
              </select>
            </label>
            <label>
              <input
                type="checkbox"
                checked={impostazioni.pause_libere ?? false}
                onChange={(evento) => cambia({ pause_libere: evento.target.checked })}
              />
              Breaks as needed
            </label>
          </>
        )}
        <button type="submit">Switch</button>
      </form>
    </details>
  )
}

// ---------- Aspetto minimo e provvisorio ----------

const STILE = `
.stanza, .stanza-porta, .stanza-chiamate {
  color: var(--inchiostro); font-size: 16px; line-height: 1.4; text-align: left; color-scheme: light;
}
.stanza {
  position: fixed; inset: 0; display: flex; flex-direction: column; gap: 8px; padding: 8px;
  box-sizing: border-box; background: var(--carta);
}
.stanza p, .stanza-porta p, .stanza-chiamate p { margin: 0; }
.stanza h1, .stanza-porta h1 { font-size: 20px; line-height: 1.2; margin: 0; letter-spacing: 0; color: inherit; }
.stanza h2 { font-size: 20px; margin: 0; color: inherit; }
.stanza h3 { font-size: 18px; margin: 8px 0; }
.stanza button, .stanza-porta button, .stanza-chiamate button, .stanza-file, .stanza summary {
  display: inline-flex; align-items: center; justify-content: center; min-height: 44px; min-width: 44px;
  box-sizing: border-box; padding: 4px 14px; border: 2px solid var(--inchiostro);
  border-radius: 10px; background: #ffffff; color: inherit; font: inherit; cursor: pointer;
}
.stanza button[aria-pressed='true'], .stanza button[aria-expanded='true'] {
  background: var(--blu); color: #ffffff;
}
.stanza button:disabled, .stanza-file:has(:disabled) { opacity: 0.6; cursor: default; }
.stanza-file:focus-within {
  outline: 3px solid var(--sole); outline-offset: 2px; box-shadow: 0 0 0 7px var(--inchiostro);
}
.stanza input, .stanza select, .stanza textarea {
  min-height: 44px; max-width: 100%; box-sizing: border-box; padding: 4px 10px;
  border: 2px solid var(--inchiostro); border-radius: 10px;
  background: #ffffff; color: inherit; font: inherit;
}
.stanza input[type='checkbox'], .stanza input[type='radio'] { min-height: 0; width: 24px; height: 24px; }
.stanza .stanza-file input { position: absolute; width: 1px; height: 1px; min-height: 0; opacity: 0; }
.stanza-file { position: relative; }
.stanza-fila, .stanza-scelte { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.stanza-fila > input { flex: 1; min-width: 140px; }
.stanza-testata { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 16px; }
.stanza-testata h1 { flex: 1; overflow-wrap: anywhere; }
.stanza-orologio { font-variant-numeric: tabular-nums; }
.stanza .stanza-avviso, .stanza-chiamate .stanza-avviso {
  display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin: 0 0 4px; padding: 6px 12px;
  border-radius: 10px; background: #ffffff; border: 2px solid var(--blu);
}
.stanza-corpo { flex: 1; min-height: 0; display: grid; grid-template-columns: 1fr 390px; gap: 8px; }
.stanza-palco, .stanza-lato { min-width: 0; min-height: 0; display: flex; flex-direction: column; gap: 8px; }
.stanza-pannello { flex: 1; min-height: 0; overflow: auto; padding: 8px; } /* spazio per il bordo di chi ha il fuoco */
.stanza-scena, .stanza-foglio {
  position: relative; flex: 1; min-height: 0; display: flex; flex-direction: column; gap: 8px;
}
.stanza-foglio { overflow: auto; }
.stanza-foglio .lavagna { height: auto; flex: 1 0 auto; }
.stanza-foglio .lavagna-area { min-height: min(60dvh, 560px); }
.stanza-foglio > .stanza-fila { padding: 4px; }
.stanza-tela { flex: 1; min-height: 0; border-radius: 14px; overflow: hidden; background: #cdd6da; }
.stanza-reazioni { position: absolute; left: 12px; bottom: 12px; pointer-events: none; }
.stanza-reazioni p {
  width: fit-content; margin-top: 4px; padding: 4px 12px; border-radius: 14px; background: #ffffff;
}
.stanza .stanza-vuoto { margin: auto; padding: 24px; text-align: center; }
.stanza-persone { list-style: none; margin: 0; padding: 0; }
.stanza-persone li { padding: 8px 0; border-bottom: 1px solid #1d2b3333; }
.stanza-persone details[open] summary { margin-bottom: 8px; }
.stanza-livello {
  display: block; width: 80px; height: 6px; margin: 4px 0; border-radius: 3px; background: #1d2b3322;
  overflow: hidden;
}
.stanza-livello span {
  display: block; height: 100%; background: var(--blu); transform: scaleX(0);
  transform-origin: left;
}
.stanza-chat { height: 100%; display: flex; flex-direction: column; gap: 8px; }
.stanza-chat [role='log'] { flex: 1; min-height: 80px; overflow: auto; overflow-wrap: anywhere; }
.stanza-studio, .stanza-cassetto { display: flex; flex-direction: column; align-items: flex-start; gap: 10px; }
.stanza-studio .stanza-cassetto { margin-top: 10px; }
.stanza-studio label { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.stanza-studio > div, .stanza-studio > form { width: 100%; }
.stanza-risposte { display: grid; gap: 8px; }
.stanza .stanza-risposte button:disabled { opacity: 1; }
.stanza-risposte .stanza-giusta { border-color: #2e7d32; background: #dff3e0; }
.stanza-carta { padding: 16px; border-radius: 14px; background: #ffffff; margin-bottom: 8px; }
.stanza-comandi { display: flex; flex-direction: column; gap: 8px; }
.stanza-porta {
  max-width: 480px; margin: 0 auto; padding: 48px 16px; display: flex; flex-direction: column; gap: 12px;
}
.stanza-porta > button { align-self: flex-start; }
.stanza-finestra {
  max-width: 360px; margin: auto; padding: 24px; border: 2px solid var(--inchiostro); border-radius: 16px;
  color: var(--inchiostro); background: #ffffff;
}
.stanza .stanza-finestra p { margin: 8px 0; }
.stanza-chiamate { position: fixed; top: 8px; left: 8px; right: 8px; z-index: 10; max-width: 560px; margin: 0 auto; }

@media (max-width: 760px) {
  .stanza { position: static; min-height: 100dvh; }
  .stanza-corpo { grid-template-columns: 1fr; }
  .stanza-scena { height: 45dvh; flex: none; }
  .stanza-foglio { flex: none; overflow: visible; }
  .stanza-comandi { position: sticky; bottom: 0; padding: 8px 0; background: var(--carta); }
}
`

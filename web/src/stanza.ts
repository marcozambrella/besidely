// Tutto quello che succede in una stanza aperta: chi c'è, lavagna, chat, foto e chiamata.
// Qui non si disegna niente: le schermate chiamano useStanza e mostrano quello che restituisce.
import { useEffect, useRef, useState } from 'react'
import { createAudioAnalyser, DisconnectReason, Room, RoomEvent, Track, VideoPresets } from 'livekit-client'
import type { LocalAudioTrack, RemoteAudioTrack } from 'livekit-client'
import { aggiornaTratti, Canale, FOGLIO_SCHERMO } from './api.ts'
import type {
  AccessoChiamata,
  MessaggiSito,
  Permesso,
  PersonaStanza,
  StatoCanale,
  StatoStanza,
  Timer,
  Tratto,
} from './api.ts'

const DURATA_REAZIONE = 4000 // millisecondi
const DURATA_SOTTOTITOLO = 6000
const ATTESA_PERMESSO = 3000 // quanto si aspetta che LiveKit sappia di un permesso appena dato
const FOTOGRAMMI_GALLERIA = 20 // al secondo, per i video presi dalla galleria
const LATO_VIDEO = 640

// ---------- Foto ----------

/** Rimpicciolisce un'immagine finché sta nei limiti del server. Restituisce un indirizzo data:image/jpeg. */
export function rimpicciolisci(
  immagine: HTMLImageElement | HTMLVideoElement | HTMLCanvasElement | ImageBitmap,
  latoMassimo: number,
  massimoCaratteri: number,
): string {
  let larghezza = immagine.width
  let altezza = immagine.height
  if (immagine instanceof HTMLVideoElement) {
    larghezza = immagine.videoWidth
    altezza = immagine.videoHeight
  }
  const tela = document.createElement('canvas')
  const pennello = tela.getContext('2d')!
  let scala = Math.min(1, latoMassimo / Math.max(larghezza, altezza))

  while (true) {
    tela.width = Math.max(1, Math.round(larghezza * scala))
    tela.height = Math.max(1, Math.round(altezza * scala))
    pennello.fillStyle = '#ffffff' // un JPEG non ha il trasparente: senza questo diventerebbe nero
    pennello.fillRect(0, 0, tela.width, tela.height)
    pennello.drawImage(immagine, 0, 0, tela.width, tela.height)
    const risultato = tela.toDataURL('image/jpeg', 0.8)
    if (risultato.length <= massimoCaratteri) {
      return risultato
    }
    scala = scala * 0.8
  }
}

/** Una foto scelta dalla galleria, pronta per la polaroid. */
export async function leggiFoto(file: File): Promise<string> {
  const immagine = await createImageBitmap(file)
  const foto = rimpicciolisci(immagine, 900, 200_000)
  immagine.close()
  return foto
}

// ---------- Tempo ----------

/** Secondi che mancano alla fine della fase, null se è senza limite. `scarto` è l'ora del server meno la nostra. */
export function secondiRimasti(timer: Timer, scarto: number): number | null {
  if (timer.finisce === null) {
    return null
  }
  let adesso = Date.now() + scarto
  if (timer.in_pausa_da !== null) {
    adesso = Date.parse(timer.in_pausa_da)
  }
  return Math.max(0, (Date.parse(timer.finisce) - adesso) / 1000)
}

// ---------- Chiamata ----------

export type StatoChiamata =
  | 'assente' // il server non ha la chiamata: la stanza funziona lo stesso, senza voce
  | 'spenta'
  | 'collegamento'
  | 'accesa'
  | 'rientro' // caduta la rete, LiveKit riprova da solo
  | 'persa' // da riaccendere a mano

/** Voce, video e schermo, che passano da LiveKit. Avvisa con `alCambio` quando c'è qualcosa da ridisegnare. */
export class Chiamata {
  stato: StatoChiamata = 'spenta'
  microfono = false
  audioBloccato = false // il browser aspetta un tocco prima di far sentire gli altri
  video: Record<string, MediaStream> = {} // id persona -> quello che mostra sullo schermo del suo avatar
  schermo: MediaStream | null = null // al massimo uno in tutta la stanza

  private stanza: Room
  private alCambio: () => void
  private alFineSchermo: () => void
  private ascolti: Record<string, { calculateVolume: () => number; cleanup: () => Promise<void> }> = {}
  private galleria: { video: HTMLVideoElement; orologio: number; traccia: MediaStreamTrack } | null = null

  constructor(alCambio: () => void, alFineSchermo: () => void) {
    this.alCambio = alCambio
    this.alFineSchermo = alFineSchermo
    // qualità bassa apposta: gli schermi degli avatar sono piccoli e i minuti gratis sono contati
    this.stanza = new Room({
      videoCaptureDefaults: { resolution: VideoPresets.h360.resolution },
      publishDefaults: { simulcast: false, videoEncoding: { maxBitrate: 350_000, maxFramerate: 20 } },
    })
    const stanza = this.stanza

    stanza.on(RoomEvent.TrackSubscribed, (traccia, _, persona) => {
      if (traccia.kind === Track.Kind.Audio) {
        traccia.attach() // crea un <audio> che si sente subito
      }
      this.aggiungi(persona.identity, traccia)
    })
    stanza.on(RoomEvent.TrackUnsubscribed, (traccia, _, persona) => {
      traccia.detach()
      this.togli(persona.identity, traccia)
    })
    stanza.on(RoomEvent.LocalTrackPublished, (pubblicata, persona) => {
      if (pubblicata.track !== undefined) {
        this.aggiungi(persona.identity, pubblicata.track)
      }
    })
    stanza.on(RoomEvent.LocalTrackUnpublished, (pubblicata, persona) => {
      if (pubblicata.track !== undefined) {
        this.togli(persona.identity, pubblicata.track)
      }
      // si può smettere anche dal pulsante del browser, o perché il permesso è stato tolto
      if (pubblicata.source === Track.Source.ScreenShare) {
        this.alFineSchermo()
      }
    })
    stanza.on(RoomEvent.Reconnecting, () => this.cambia('rientro'))
    stanza.on(RoomEvent.Reconnected, () => this.cambia('accesa'))
    stanza.on(RoomEvent.Disconnected, (motivo) => {
      this.microfono = false
      if (motivo === DisconnectReason.CLIENT_INITIATED) {
        this.cambia('spenta')
      } else {
        this.cambia('persa')
      }
    })
    stanza.on(RoomEvent.AudioPlaybackStatusChanged, () => {
      this.audioBloccato = !stanza.canPlaybackAudio
      this.alCambio()
    })
  }

  private cambia(stato: StatoChiamata) {
    this.stato = stato
    this.alCambio()
  }

  private aggiungi(id: string, traccia: Track) {
    if (traccia.source === Track.Source.Microphone) {
      this.ascolti[id] = createAudioAnalyser(traccia as LocalAudioTrack | RemoteAudioTrack)
    } else if (traccia.source === Track.Source.Camera) {
      this.video[id] = new MediaStream([traccia.mediaStreamTrack])
    } else if (traccia.source === Track.Source.ScreenShare) {
      this.schermo = new MediaStream([traccia.mediaStreamTrack])
    }
    this.alCambio()
  }

  private togli(id: string, traccia: Track) {
    if (traccia.source === Track.Source.Microphone && this.ascolti[id] !== undefined) {
      this.ascolti[id].cleanup()
      delete this.ascolti[id]
    } else if (traccia.source === Track.Source.Camera) {
      delete this.video[id]
    } else if (traccia.source === Track.Source.ScreenShare) {
      this.schermo = null
    }
    this.alCambio()
  }

  /** Quanto forte sta parlando una persona, da 0 a 1. Si può chiamare a ogni fotogramma: muove la bocca. */
  volume(id: string): number {
    if (this.ascolti[id] === undefined || (id === this.stanza.localParticipant.identity && !this.microfono)) {
      return 0
    }
    return this.ascolti[id].calculateVolume()
  }

  async collega(accesso: AccessoChiamata) {
    this.cambia('collegamento')
    try {
      await this.stanza.connect(accesso.indirizzo, accesso.token)
    } catch {
      this.cambia('persa')
      return
    }
    this.cambia('accesa')
  }

  /** Va chiamata da un tocco: alcuni browser fanno sentire l'audio solo così. */
  sbloccaAudio() {
    return this.stanza.startAudio()
  }

  /** Lancia l'errore del browser se il microfono è vietato o non c'è. */
  async accendiMicrofono(acceso: boolean) {
    await this.stanza.localParticipant.setMicrophoneEnabled(acceso)
    this.microfono = acceso
    this.alCambio()
  }

  async mostraCamera() {
    await this.togliVideo()
    await this.stanza.localParticipant.setCameraEnabled(true)
  }

  /** Un video della galleria, senza suono. Si copia su un canvas perché Safari non sa trasmettere un <video>. */
  async mostraFilmato(file: File) {
    await this.togliVideo()
    const video = document.createElement('video')
    video.src = URL.createObjectURL(file)
    video.muted = true
    video.loop = true
    video.playsInline = true
    try {
      await video.play()
    } catch (guasto) {
      URL.revokeObjectURL(video.src) // un formato che questo browser non sa leggere
      throw guasto
    }

    const tela = document.createElement('canvas')
    const scala = Math.min(1, LATO_VIDEO / Math.max(video.videoWidth, video.videoHeight))
    tela.width = Math.round(video.videoWidth * scala)
    tela.height = Math.round(video.videoHeight * scala)
    const pennello = tela.getContext('2d')!
    const orologio = window.setInterval(() => {
      pennello.drawImage(video, 0, 0, tela.width, tela.height)
    }, 1000 / FOTOGRAMMI_GALLERIA)
    const traccia = tela.captureStream(FOTOGRAMMI_GALLERIA).getVideoTracks()[0]
    this.galleria = { video, orologio, traccia }
    await this.stanza.localParticipant.publishTrack(traccia, { source: Track.Source.Camera })
  }

  async togliVideo() {
    if (this.galleria !== null) {
      const { video, orologio, traccia } = this.galleria
      this.galleria = null
      clearInterval(orologio)
      video.pause()
      URL.revokeObjectURL(video.src)
      await this.stanza.localParticipant.unpublishTrack(traccia, true)
      return
    }
    const camera = this.stanza.localParticipant.getTrackPublication(Track.Source.Camera)
    if (camera !== undefined && camera.track !== undefined) {
      // non basta spegnerla: resterebbe accesa la spia accanto alla webcam
      await this.stanza.localParticipant.unpublishTrack(camera.track, true)
    }
  }

  /** Apre la finestra del browser per scegliere cosa condividere. Va chiamata da un tocco. */
  async condividiSchermo() {
    // il permesso può arrivare prima dal nostro server che da LiveKit
    const scadenza = Date.now() + ATTESA_PERMESSO
    while (!this.puoCondividere() && Date.now() < scadenza) {
      await new Promise((fatto) => setTimeout(fatto, 100))
    }
    await this.stanza.localParticipant.setScreenShareEnabled(
      true,
      { contentHint: 'detail' }, // meglio testi nitidi che movimenti fluidi
      { videoEncoding: { maxBitrate: 1_200_000, maxFramerate: 10 } },
    )
  }

  private puoCondividere(): boolean {
    const permessi = this.stanza.localParticipant.permissions
    if (permessi === undefined) {
      return false
    }
    const schermo = Track.sourceToProto(Track.Source.ScreenShare)
    return permessi.canPublishSources.length === 0 || permessi.canPublishSources.includes(schermo)
  }

  staCondividendo(): boolean {
    return this.stanza.localParticipant.isScreenShareEnabled
  }

  smettiDiCondividere() {
    return this.stanza.localParticipant.setScreenShareEnabled(false)
  }

  async spegni() {
    if (this.galleria !== null) {
      clearInterval(this.galleria.orologio)
      URL.revokeObjectURL(this.galleria.video.src)
      this.galleria = null
    }
    for (const id of Object.keys(this.ascolti)) {
      this.ascolti[id].cleanup()
    }
    this.ascolti = {}
    this.video = {}
    this.schermo = null
    await this.stanza.disconnect()
  }
}

// ---------- La stanza ----------

export interface MessaggioChat {
  numero: number
  da: string
  testo: string
}

export interface Reazione {
  numero: number
  da: string
  nome: string
}

export interface Avviso {
  numero: number // due errori uguali di fila sono due avvisi diversi
  codice: string
  messaggio: string
}

let ultimoNumero = 0
function numeroNuovo(): number {
  ultimoNumero = ultimoNumero + 1
  return ultimoNumero
}

/** Entra nella stanza e resta collegato finché la schermata è aperta. `io` è l'id di chi usa questo sito. */
export function useStanza(codice: string, io: string) {
  const [collegamento, setCollegamento] = useState<StatoCanale>('collegamento')
  const [stato, setStato] = useState<StatoStanza | null>(null)
  const [scarto, setScarto] = useState(0)
  const [tratti, setTratti] = useState<Tratto[]>([])
  const [sfondo, setSfondo] = useState<string | null>(null)
  const [foto, setFoto] = useState<Record<string, string>>({}) // id persona -> la foto sulla sua polaroid
  const [chat, setChat] = useState<MessaggioChat[]>([])
  const [reazioni, setReazioni] = useState<Reazione[]>([])
  const [sottotitoli, setSottotitoli] = useState<Record<string, string>>({}) // id persona -> ultima frase
  const [avviso, setAvviso] = useState<Avviso | null>(null)
  const [finita, setFinita] = useState(false) // il gruppo ha finito e il server ha segnato i bonus
  const [chiamata, setChiamata] = useState<Chiamata | null>(null)
  const [, setGiro] = useState(0) // cambia solo per ridisegnare quando cambia la chiamata

  const canale = useRef<Canale | null>(null)
  const mostrato = useRef<MessaggiSito['mostra']>({ cosa: 'niente' }) // quello che ho in mano adesso

  function aggiungiReazione(da: string, nome: string) {
    const reazione = { numero: numeroNuovo(), da, nome }
    setReazioni((attuali) => [...attuali, reazione])
    setTimeout(() => {
      setReazioni((attuali) => attuali.filter((altra) => altra !== reazione))
    }, DURATA_REAZIONE)
  }

  function annuncia(cosa: MessaggiSito['mostra']) {
    mostrato.current = cosa
    canale.current?.invia('mostra', cosa)
  }

  useEffect(() => {
    const nuovo = new Canale(codice)
    const voce = new Chiamata(
      () => setGiro((giro) => giro + 1),
      () => {
        // se intanto ho già tirato fuori altro non c'è niente da annunciare
        if (mostrato.current.cosa === 'schermo') {
          annuncia({ cosa: 'niente' })
        }
      },
    )
    canale.current = nuovo
    setChiamata(voce)
    const orologi: Record<string, number> = {} // id persona -> quando togliere il suo sottotitolo

    function riceviStato(arrivato: StatoStanza) {
      setStato(arrivato)
      setScarto(Date.parse(arrivato.ora) - Date.now())
      if (chiCondivide(arrivato) === null) {
        // il foglio sopra lo schermo sparisce insieme allo schermo
        setTratti((attuali) => attuali.filter((tratto) => tratto.foglio !== FOGLIO_SCHERMO))
      }
      if (arrivato.timer.fase !== 'fine') {
        setFinita(false)
      }
    }

    nuovo.ascolta('collegamento', (messaggio) => {
      setCollegamento(messaggio.stato)
      if (messaggio.stato === 'collegato') {
        // il server può essere rimasto a prima della caduta, o di una pagina ricaricata
        nuovo.invia('mostra', mostrato.current)
      }
      if (messaggio.stato === 'rifiutato') {
        voce.spegni()
      }
    })
    nuovo.ascolta('benvenuto', (messaggio) => {
      if (messaggio.livekit === null) {
        voce.stato = 'assente'
      }
      setFoto({})
      riceviStato(messaggio.stato)
    })
    nuovo.ascolta('stato', (messaggio) => riceviStato(messaggio.stato))
    nuovo.ascolta('foglio', (messaggio) => {
      if (messaggio.foglio !== FOGLIO_SCHERMO) {
        setSfondo(messaggio.sfondo)
      }
      // al rientro qui c'è ancora quello che abbiamo scritto da scollegati: va rimesso sopra
      const arretrati = nuovo.coda
      setTratti((attuali) => {
        let nuovi = aggiornaTratti(attuali, messaggio)
        for (const arretrato of arretrati) {
          if (arretrato.foglio === messaggio.foglio) {
            nuovi = aggiornaTratti(nuovi, arretrato)
          }
        }
        return nuovi
      })
    })
    nuovo.ascolta('tratto', (messaggio) => setTratti((attuali) => aggiornaTratti(attuali, messaggio)))
    nuovo.ascolta('cancella_tratto', (messaggio) => setTratti((attuali) => aggiornaTratti(attuali, messaggio)))
    nuovo.ascolta('pulisci', (messaggio) => setTratti((attuali) => aggiornaTratti(attuali, messaggio)))
    nuovo.ascolta('chat', (messaggio) => {
      const riga = { numero: numeroNuovo(), da: messaggio.da, testo: messaggio.testo }
      setChat((attuale) => [...attuale, riga])
    })
    nuovo.ascolta('reazione', (messaggio) => aggiungiReazione(messaggio.da, messaggio.nome))
    nuovo.ascolta('sottotitolo', (messaggio) => {
      setSottotitoli((attuali) => ({ ...attuali, [messaggio.da]: messaggio.testo }))
      clearTimeout(orologi[messaggio.da])
      orologi[messaggio.da] = window.setTimeout(() => {
        setSottotitoli((attuali) => ({ ...attuali, [messaggio.da]: '' }))
      }, DURATA_SOTTOTITOLO)
    })
    nuovo.ascolta('mostra', (messaggio) => {
      setFoto((attuali) => ({ ...attuali, [messaggio.da]: messaggio.immagine }))
    })
    nuovo.ascolta('voce', async (messaggio) => {
      await voce.collega(messaggio.livekit)
      if (voce.stato === 'accesa') {
        nuovo.invia('voce_collegata', {})
      }
    })
    nuovo.ascolta('sessione_finita', () => setFinita(true))
    nuovo.ascolta('errore', (messaggio) => {
      setAvviso({ numero: numeroNuovo(), codice: messaggio.codice, messaggio: messaggio.messaggio })
    })

    return () => {
      voce.spegni()
      nuovo.chiudi()
    }
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [codice])

  // ---------- Quello che si può fare ----------

  function invia<Tipo extends keyof MessaggiSito>(tipo: Tipo, campi: MessaggiSito[Tipo]): boolean {
    return canale.current !== null && canale.current.invia(tipo, campi)
  }

  let ioPersona: PersonaStanza | null = null
  let schermoDi: string | null = null
  if (stato !== null) {
    for (const persona of stato.persone) {
      if (persona.id === io) {
        ioPersona = persona
      }
    }
    schermoDi = chiCondivide(stato)
  }

  function posso(cosa: Permesso): boolean {
    return ioPersona !== null && ioPersona.permessi.includes(cosa)
  }

  /** Restituisce false se non è partito: allora il testo va lasciato dov'è, così la persona può riprovare. */
  function scriviInChat(testo: string): boolean {
    if (!invia('chat', { testo })) {
      return false
    }
    setChat((attuale) => [...attuale, { numero: numeroNuovo(), da: io, testo }])
    return true
  }

  function reagisci(nome: string) {
    if (invia('reazione', { nome })) {
      aggiungiReazione(io, nome)
    }
  }

  function scrivi(pezzo: Tratto) {
    setTratti((attuali) => aggiornaTratti(attuali, { tipo: 'tratto', ...pezzo }))
    invia('tratto', pezzo)
  }

  function cancella(foglio: number, id: string) {
    // i tratti degli altri li toglie solo chi decide: host e teacher, oppure chi condivide lo schermo
    let decidoIo = ioPersona !== null && ioPersona.ruolo !== 'student'
    if (foglio === FOGLIO_SCHERMO) {
      decidoIo = schermoDi === io
    }
    for (const tratto of tratti) {
      if (tratto.id === id && tratto.da !== io && !decidoIo) {
        return
      }
    }
    setTratti((attuali) => aggiornaTratti(attuali, { tipo: 'cancella_tratto', foglio, id }))
    invia('cancella_tratto', { foglio, id })
  }

  function pulisci(foglio: number) {
    setTratti((attuali) => aggiornaTratti(attuali, { tipo: 'pulisci', foglio }))
    invia('pulisci', { foglio })
  }

  // L'avatar tiene in mano una cosa sola: chi ne tira fuori un'altra mette via la prima

  async function smettiDiTrasmettere() {
    await chiamata!.togliVideo()
    if (chiamata!.staCondividendo()) {
      await chiamata!.smettiDiCondividere()
    }
  }

  async function mostraFoto(immagine: string) {
    setFoto((attuali) => ({ ...attuali, [io]: immagine })) // agli altri la manda il server, a noi no
    annuncia({ cosa: 'foto', immagine })
    await smettiDiTrasmettere()
  }

  async function mostraCartello(testo: string) {
    annuncia({ cosa: 'cartello', testo })
    await smettiDiTrasmettere()
  }

  /** Senza file usa la fotocamera. Lancia l'errore del browser se è vietata o se il video non si legge. */
  async function mostraVideo(file: File | null) {
    if (file === null) {
      await chiamata!.mostraCamera()
    } else {
      await chiamata!.mostraFilmato(file)
    }
    annuncia({ cosa: 'video', dal_vivo: file === null })
    if (chiamata!.staCondividendo()) {
      await chiamata!.smettiDiCondividere()
    }
  }

  async function condividiSchermo() {
    await chiamata!.condividiSchermo()
    annuncia({ cosa: 'schermo' })
    await chiamata!.togliVideo()
  }

  async function mettiVia() {
    annuncia({ cosa: 'niente' })
    await smettiDiTrasmettere()
  }

  /** Va chiamata da un tocco: il browser chiede il microfono solo quando lo si accende. */
  function entraInVoce() {
    chiamata!.sbloccaAudio()
    invia('voce', {})
  }

  return {
    collegamento,
    stato,
    scarto,
    ioPersona,
    schermoDi,
    tratti,
    sfondo,
    foto,
    chat,
    reazioni,
    sottotitoli,
    avviso,
    finita,
    chiamata,
    invia,
    posso,
    scriviInChat,
    reagisci,
    scrivi,
    cancella,
    pulisci,
    mostraFoto,
    mostraCartello,
    mostraVideo,
    condividiSchermo,
    mettiVia,
    entraInVoce,
  }
}

export type StanzaAperta = ReturnType<typeof useStanza>

function chiCondivide(stato: StatoStanza): string | null {
  for (const persona of stato.persone) {
    if (persona.mostra !== null && persona.mostra.cosa === 'schermo') {
      return persona.id
    }
  }
  return null
}

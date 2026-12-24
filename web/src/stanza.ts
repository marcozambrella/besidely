// Tutto quello che succede in una stanza aperta: chi c'è, lavagna, chat, foto, chiamata e tempo di studio.
// Qui non si disegna niente: le schermate chiamano useStanza e useSessione e mostrano quello che restituiscono.
import { useEffect, useRef, useState } from 'react'
import { createAudioAnalyser, DisconnectReason, Room, RoomEvent, Track, VideoPresets } from 'livekit-client'
import type { LocalAudioTrack, RemoteAudioTrack } from 'livekit-client'
import {
  aggiornaTratti,
  battitoSessione,
  Canale,
  ErroreServer,
  finisciSessione,
  FOGLIO_SCHERMO,
  iniziaSessione,
  leggiInviti,
  rifiutaInvito,
} from './api.ts'
import type {
  AccessoChiamata,
  EsitoSessione,
  Invito,
  MessaggiSito,
  Permesso,
  PersonaStanza,
  StatoCanale,
  StatoStanza,
  Timer,
  Tratto,
} from './api.ts'

const DURATA_REAZIONE = 4000 // millisecondi
const ATTESA_PERMESSO = 3000 // quanto si aspetta che LiveKit sappia di un permesso appena dato
const FOTOGRAMMI_GALLERIA = 20 // al secondo, per i video presi dalla galleria
const LATO_VIDEO = 640
const PAUSA_BATTITO = 30_000 // ogni quanto si dice al server "sto ancora studiando"
const PAUSA_INVITI = 5000 // ogni quanto si chiede se qualcuno ci sta chiamando
const PAUSA_INVITI_NASCOSTA = 15_000 // con la scheda in secondo piano: il server gratuito ha poco processore
const ATTESA_BONUS = 5000 // se `sessione_finita` non arriva, dopo un po' si chiude lo stesso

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

/** Secondi da quando è cominciata la fase: per le modalità senza una fine, come Flow. */
export function secondiPassati(timer: Timer, scarto: number): number {
  let adesso = Date.now() + scarto
  if (timer.in_pausa_da !== null) {
    adesso = Date.parse(timer.in_pausa_da)
  }
  return Math.max(0, (adesso - Date.parse(timer.iniziata!)) / 1000)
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
  tolto = false // è stato il server a staccarci: succede a chi non risponde a "Still here?"
  video: Record<string, MediaStream> = {} // id persona -> quello che mostra sullo schermo del suo avatar
  schermo: MediaStream | null = null // al massimo uno in tutta la stanza

  private stanza: Room
  private alCambio: () => void
  private alFine: (cosa: 'video' | 'schermo') => void
  private ascolti: Record<string, { calculateVolume: () => number; cleanup: () => Promise<void> }> = {}
  private galleria: { video: HTMLVideoElement; orologio: number; traccia: MediaStreamTrack } | null = null

  constructor(alCambio: () => void, alFine: (cosa: 'video' | 'schermo') => void) {
    this.alCambio = alCambio
    this.alFine = alFine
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
        this.alFine('schermo')
      }
    })
    stanza.on(RoomEvent.Reconnecting, () => this.cambia('rientro'))
    stanza.on(RoomEvent.Reconnected, () => this.cambia('accesa'))
    stanza.on(RoomEvent.Disconnected, (motivo) => {
      this.microfono = false
      this.tolto = motivo === DisconnectReason.PARTICIPANT_REMOVED
      // fuori dalla chiamata nessuno vede più niente: l'avatar mette via quello che mostrava
      this.fermaGalleria()
      this.alFine('video')
      this.alFine('schermo')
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
    this.tolto = false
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

  private fermaGalleria() {
    if (this.galleria !== null) {
      clearInterval(this.galleria.orologio)
      this.galleria.video.pause()
      URL.revokeObjectURL(this.galleria.video.src)
      this.galleria = null
    }
  }

  async togliVideo() {
    if (this.galleria !== null) {
      const { traccia } = this.galleria
      this.fermaGalleria()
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
    this.fermaGalleria()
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
      (cosa) => {
        // se intanto ho già tirato fuori altro non c'è niente da annunciare
        if (mostrato.current.cosa === cosa) {
          annuncia({ cosa: 'niente' })
        }
      },
    )
    canale.current = nuovo
    setChiamata(voce)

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
    nuovo.ascolta('cancella_tratto', (messaggio) =>
      setTratti((attuali) => aggiornaTratti(attuali, messaggio)),
    )
    nuovo.ascolta('pulisci', (messaggio) => setTratti((attuali) => aggiornaTratti(attuali, messaggio)))
    nuovo.ascolta('chat', (messaggio) => {
      const riga = { numero: numeroNuovo(), da: messaggio.da, testo: messaggio.testo }
      setChat((attuale) => [...attuale, riga])
    })
    nuovo.ascolta('reazione', (messaggio) => aggiungiReazione(messaggio.da, messaggio.nome))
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

// ---------- Chiamate in arrivo ----------

/** Le chiamate che squillano per me, ovunque io sia nel sito. Da usare una volta sola, nella pagina più esterna. */
export function useInviti(collegato: boolean) {
  const [inviti, setInviti] = useState<Invito[]>([])

  useEffect(() => {
    if (!collegato) {
      return
    }
    let attuale = true
    let sveglia = 0
    async function chiedi() {
      try {
        const arrivati = await leggiInviti()
        if (attuale) {
          setInviti(arrivati)
        }
      } catch {
        // manca la rete: si riprova al prossimo giro
      }
      if (attuale) {
        sveglia = window.setTimeout(chiedi, document.hidden ? PAUSA_INVITI_NASCOSTA : PAUSA_INVITI)
      }
    }
    chiedi()
    return () => {
      attuale = false
      clearTimeout(sveglia)
      setInviti([])
    }
  }, [collegato])

  async function rifiuta(codice: string) {
    setInviti((attuali) => attuali.filter((invito) => invito.codice !== codice))
    await rifiutaInvito(codice)
  }

  return { inviti, rifiuta }
}

// ---------- Tempo di studio ----------

/** Conta lo studio di chi è nella stanza: comincia col timer, manda il battito, alla fine riscuote le monete. */
export function useSessione(stanza: StanzaAperta, io: string, idCorso?: string) {
  const [minuti, setMinuti] = useState(0) // di questa sessione
  const [minutiOggi, setMinutiOggi] = useState<number | null>(null) // null = il server non l'ha ancora detto
  const [esito, setEsito] = useState<EsitoSessione | null>(null)
  const [aspettato, setAspettato] = useState(false)
  const idSessione = useRef<string | null>(null)
  const haSpiegato = useRef(false)
  const giuste = useRef(0)

  const stato = stanza.stato
  const fase = stato === null ? 'attesa' : stato.timer.fase
  const finita = fase === 'fine'
  const modalitaAdesso = stato?.modalita
  const libera = modalitaAdesso === 'libera' // Open Room: niente timer, si conta tutto il tempo passato dentro
  const conta = libera || (stato !== null && fase !== 'attesa' && !finita && !stato.timer.in_pausa)

  useEffect(() => {
    if (!conta) {
      return
    }
    async function batti() {
      try {
        if (idSessione.current === null) {
          const { codice, modalita, impostazioni } = stato!
          const previsti = (impostazioni.minuti ?? 25) * (impostazioni.giri ?? 1)
          const nuova = await iniziaSessione({
            modalita,
            minuti_previsti: libera ? undefined : Math.min(Math.max(previsti, 1), 600),
            codice_stanza: codice,
            id_corso: idCorso,
          })
          idSessione.current = nuova.id_sessione
          setMinuti(0)
          setEsito(null)
          return
        }
        const conto = await battitoSessione(idSessione.current)
        setMinuti(conto.minuti)
        setMinutiOggi(conto.minuti_oggi)
      } catch (guasto) {
        if (guasto instanceof ErroreServer && guasto.codice === 'sessione_finita') {
          idSessione.current = null // l'ha chiusa un'altra scheda: al prossimo battito se ne apre una nuova
        }
        // se invece manca la rete si riprova tra 30 secondi: i buchi sotto i 2 minuti contano lo stesso
      }
    }
    batti()
    const orologio = setInterval(batti, PAUSA_BATTITO)
    return () => clearInterval(orologio)
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [conta])

  useEffect(() => {
    if (!finita) {
      return
    }
    const attesa = setTimeout(() => setAspettato(true), ATTESA_BONUS)
    return () => {
      clearTimeout(attesa)
      setAspettato(false)
    }
  }, [finita])

  let risposteGiuste = 0
  if (stato !== null && 'giuste' in stato.gioco) {
    risposteGiuste = stato.gioco.giuste[io] ?? 0
  }
  useEffect(() => {
    giuste.current = risposteGiuste
  }, [risposteGiuste])
  const spiegoIo = stato !== null && 'chi' in stato.gioco && stato.gioco.chi === io
  useEffect(() => {
    if (spiegoIo) {
      haSpiegato.current = true
    }
  }, [spiegoIo])

  /** Chiude la sessione e restituisce il riepilogo, anche prima della fine se si esce. Lancia ErroreServer. */
  async function concludi(nota = '') {
    const id = idSessione.current
    if (id === null) {
      return null
    }
    idSessione.current = null // subito: se intanto ne comincia un'altra, i battiti non devono finire in questa
    const fine = { nota, risposte_giuste: giuste.current, ha_spiegato: haSpiegato.current }
    let riepilogo
    try {
      riepilogo = await finisciSessione(id, fine)
    } catch (guasto) {
      if (idSessione.current === null) {
        idSessione.current = id // si può riprovare
      }
      throw guasto
    }
    haSpiegato.current = false
    if (idSessione.current === null) {
      setEsito(riepilogo)
    }
    if (riepilogo.oggetti_stanza.length > 0) {
      stanza.invia('oggetti', {}) // se la stanza mostra i miei, il nuovo deve comparire subito
    }
    return riepilogo
  }

  // In Open Room la fine è quando l'host cambia modalità. Nelle altre qui si chiude da sola la sessione che nessuno
  // ha riscosso, quando se ne comincia un'altra.
  useEffect(() => {
    if (!libera && !finita) {
      return
    }
    return () => {
      concludi().catch(() => {}) // senza rete la chiude il server da solo, con i minuti fatti finora
    }
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [modalitaAdesso, finita])

  // prima di riscuotere si aspetta che il server abbia segnato il bonus di gruppo
  const pronta = finita && (stanza.finita || aspettato)
  return { minuti, minutiOggi, esito, pronta, concludi }
}

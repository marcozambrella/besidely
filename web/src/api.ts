// Tutto quello che il sito dice al server passa da qui. I nomi dei campi sono quelli del contratto.
// Prima le richieste normali (account, progressi, negozio, stanze, appunti), in fondo il canale delle stanze.

// vuoto = il server sta allo stesso indirizzo del sito
const SERVER: string = import.meta.env.VITE_SERVER ?? ''

// ---------- Base ----------

export class ErroreServer extends Error {
  codice: string // per il sito, es. 'quota_finita'
  messaggio: string // frase in inglese da mostrare

  constructor(codice: string, messaggio: string) {
    super(messaggio)
    this.codice = codice
    this.messaggio = messaggio
  }
}

const POSTO_TOKEN = 'besidely_token'

/** Evento della finestra: il server non riconosce più l'accesso e il sito torna alla pagina per entrare. */
export const ACCESSO_SCADUTO = 'accesso-scaduto'

// il token vive in questa variabile: localStorage può essere vietato dal browser e serve solo a ritrovarlo dopo
let token: string | null = null
try {
  token = localStorage.getItem(POSTO_TOKEN)
} catch {
  // si resta fuori: basterà accedere di nuovo
}

function salvaToken(nuovo: string | null) {
  token = nuovo
  try {
    if (nuovo === null) {
      localStorage.removeItem(POSTO_TOKEN)
    } else {
      localStorage.setItem(POSTO_TOKEN, nuovo)
    }
  } catch {
    // vale fino a quando si chiude la pagina
  }
}

/** Dice se c'è un accesso salvato. Se è ancora buono lo sa solo il server. */
export function haAccesso(): boolean {
  return token !== null
}

async function chiama<Risposta>(metodo: string, indirizzo: string, corpo?: object): Promise<Risposta> {
  const intestazioni: Record<string, string> = {}
  if (token !== null) {
    intestazioni['Authorization'] = 'Bearer ' + token
  }
  if (corpo !== undefined) {
    intestazioni['Content-Type'] = 'application/json'
  }

  let risposta
  let dati
  try {
    risposta = await fetch(SERVER + '/api' + indirizzo, {
      method: metodo,
      headers: intestazioni,
      body: JSON.stringify(corpo),
    })
    dati = await risposta.json()
  } catch {
    // niente rete, oppure il server gratuito dorme e al suo posto risponde una pagina che non è JSON
    throw new ErroreServer(
      'server_irraggiungibile',
      "We can't reach the server. It may be waking up: wait about a minute and try again.",
    )
  }
  if (risposta.ok) {
    return dati
  }

  if (dati.detail === undefined || dati.detail.codice === undefined) {
    // FastAPI ha rifiutato i campi da solo, con una forma tutta sua
    throw new ErroreServer('dati_non_validi', 'Something in this form is not right. Check it and try again.')
  }
  if (dati.detail.codice === 'accesso_scaduto') {
    salvaToken(null)
    window.dispatchEvent(new Event(ACCESSO_SCADUTO))
  }
  throw new ErroreServer(dati.detail.codice, dati.detail.messaggio)
}

/** Da chiamare appena si apre il sito: il server gratuito si addormenta e ci mette circa un minuto a svegliarsi. */
export function svegliaServer() {
  return chiama<{ ok: boolean }>('GET', '/salute')
}

// ---------- Account ----------

export interface Avatar {
  pelle?: string
  capelli?: string
  colore_capelli?: string
  maglia?: string // colore della felpa
  maniche?: string // colore
  pantaloni?: string // colore
  corpo?: string
  testa?: string
  viso?: string
  mano?: string
  schiena?: string
  occhi?: string
  colore_occhi?: string
  naso?: string
  forma_viso?: string
  lentiggini?: string // 'si' o niente
  vestito?: string
  scarpe?: string
  colore_scarpe?: string // colore
  sopracciglia?: string
  bocca?: string
  barba?: string
  guance?: string // 'si' o niente
  nei?: string
  // cursori da -100 a 100: 0 è il tratto com'è nato, vedi viso.ts
  occhi_grandezza?: number
  occhi_altezza?: number
  occhi_distanza?: number
  occhi_giro?: number
  sopracciglia_grandezza?: number
  sopracciglia_altezza?: number
  sopracciglia_distanza?: number
  sopracciglia_giro?: number
  naso_grandezza?: number
  naso_altezza?: number
  bocca_grandezza?: number
  bocca_altezza?: number
  altezza?: number
  larghezza?: number
  statura?: string // di chi si è salvato prima dei cursori
  corporatura?: string
}

/** Quello che ha addosso Sid, una voce per posto: gli id del catalogo. */
export interface VestitiSid {
  stile?: string
  fiamma?: string
  effetto?: string
  pantaloncini?: string // questi due sono id di un completo, e possono essere di due completi diversi
  scarpe?: string
  corpo?: string
  testa?: string
  viso?: string
}

export type Livello = 'high_school' | 'college'
export type Anno = 'freshman' | 'sophomore' | 'junior' | 'senior' | 'graduate'

export interface Utente {
  id: string
  email: string
  soprannome: string
  livello: Livello
  anno: Anno
  fuso: string
  codice_amico: string
  monete: number
  obiettivo_minuti: number
  avatar: Avatar
  sid: VestitiSid
  banner: string
  preferenze: Record<string, unknown> // impostazioni di accessibilità, le decide il sito
}

export interface Iscrizione {
  email: string
  password: string
  soprannome: string
  nascita: string // AAAA-MM-GG
  livello: Livello
  anno: Anno
  fuso: string // es. America/New_York
  codice_giudici?: string // salta il controllo delle VPN e i limiti personali dell'AI; se è sbagliato si ignora
}

export interface ModificheUtente {
  soprannome?: string
  livello?: Livello
  anno?: Anno
  fuso?: string
  obiettivo_minuti?: number
  avatar?: Avatar
  sid?: VestitiSid
  banner?: string
  ricorso?: boolean // chiede il secondo controllo per la foto che il primo ha fermato
  preferenze?: Record<string, unknown>
  codice_giudici?: string // per il giudice che si era iscritto senza
}

interface Accesso {
  token: string
  utente: Utente
}

/** Errori: eta_minima, email_usata, nome_non_adatto, proxy (VPN accesa). */
export async function registrati(dati: Iscrizione): Promise<Utente> {
  const accesso = await chiama<Accesso>('POST', '/registrati', dati)
  salvaToken(accesso.token)
  return accesso.utente
}

export async function accedi(email: string, password: string): Promise<Utente> {
  const accesso = await chiama<Accesso>('POST', '/accedi', { email, password })
  salvaToken(accesso.token)
  return accesso.utente
}

export async function esci() {
  try {
    await chiama('POST', '/esci')
  } catch {
    // anche se il server non risponde, da questo browser si esce
  }
  salvaToken(null)
}

export function leggiUtente() {
  return chiama<Utente>('GET', '/io')
}

/**
 * Può rispondere `nome_non_adatto`: allora si chiede un altro soprannome.
 * Un'immagine nuova nel banner può essere fermata: `foto_fermata` (si può fare ricorso), poi `foto_rifiutata`.
 */
export function cambiaUtente(modifiche: ModificheUtente) {
  return chiama<Utente>('PATCH', '/io', modifiche)
}

export async function eliminaAccount() {
  await chiama('DELETE', '/io')
  salvaToken(null)
}

// ---------- Corsi ----------

export interface NuovoCorso {
  nome: string
  materia: string
  tipo: 'regular' | 'honors' | 'ap' | 'college'
  data_esame?: string | null
}

export interface Corso extends NuovoCorso {
  id: string
}

export function leggiCorsi() {
  return chiama<Corso[]>('GET', '/corsi')
}

export function creaCorso(corso: NuovoCorso) {
  return chiama<Corso>('POST', '/corsi', corso)
}

export function eliminaCorso(id: string) {
  return chiama('DELETE', '/corsi/' + id)
}

// ---------- Amici ----------

export interface Presenza {
  stato: 'studying' | 'online' | 'offline'
  corso?: string | null
  modalita?: Modalita
  da?: string // ora di inizio
  codice_stanza?: string | null
}

export interface Amico {
  id: string
  soprannome: string
  avatar: Avatar
  presenza: Presenza
  streak: number
  streak_insieme: number
  settimana_insieme: Settimana
  stanza_mese: StanzaMese
  id_aula: string // la stanza di noi due
  compleanno_oggi: boolean
  proposta: { giorni_settimana: number; mia: boolean } | null // mia = aspetto la risposta, altrimenti tocca a me
}

/**
 * Gli oggetti guadagnati questo mese in un'aula, cioè da un insieme di persone. Escono a caso, uno al giorno, e sono
 * in ordine di arrivo: il primo di ogni tipo sta sul primo punto di quel tipo (oggetti.ts).
 */
export interface StanzaMese {
  mese: string // es. "2027-01"
  oggetti: string[]
  oggetti_totali: number
  oggetto_di_oggi: string | null // null se deve ancora arrivare
}

/** I giorni di studio della settimana: la fiamma cresce da `fatti` = 0 a `fatti` = `obiettivo`. */
export interface Settimana {
  fatti: number // può anche superare l'obiettivo
  obiettivo: number // giorni a settimana, da 2 a 7
  obiettivo_prossimo: number // se è diverso vale da lunedì
  salva_streak: number // quanti ne restano questo mese: si usano da soli
  libera: boolean // cominciata a metà: questa settimana non si conta, niente avvisi
}

export interface PersonaVicina {
  id: string
  soprannome: string
  avatar: Avatar
}

export interface Mascotte {
  livello: number // da 0 a 5
  umore: 'assonnato' | 'sereno' | 'contento' | 'allegro' | 'entusiasta' | 'raggiante'
  spenta: boolean // la streak c'era e si è persa: Sid è grigio fino al primo giorno che vale
}

export interface Profilo {
  id: string
  soprannome: string
  avatar: Avatar
  sid: VestitiSid
  banner: string // id del catalogo, oppure 'caricato': allora l'immagine è qui sotto
  immagine_banner: string | null
  streak: number
  mascotte: Mascotte
  ore: number
  materie: string[]
}

export function leggiAmici() {
  return chiama<Amico[]>('GET', '/amici')
}

/** Risponde 'amici' se l'altra persona aveva già mandato la sua richiesta. */
export function chiediAmicizia(codiceAmico: string) {
  return chiama<{ stato: 'richiesta' | 'amici' }>('POST', '/amici', { codice_amico: codiceAmico })
}

/** Lo stesso senza codice amico, a chi è nella mia stanza. Errori: non_e_qui, sei_tu, bloccato_da_te. */
export function chiediAmiciziaQui(codiceStanza: string, idPersona: string) {
  const indirizzo = '/stanze/' + codiceStanza + '/amici/' + idPersona
  return chiama<{ stato: 'richiesta' | 'amici' }>('POST', indirizzo)
}

/** `bloccati`: gli id di chi ho bloccato io. */
export function leggiRichiesteAmicizia() {
  type Richieste = { ricevute: PersonaVicina[]; inviate: PersonaVicina[]; bloccati: string[] }
  return chiama<Richieste>('GET', '/amici/richieste')
}

export function accettaAmico(id: string) {
  return chiama('POST', '/amici/' + id + '/accetta')
}

export function togliAmico(id: string) {
  return chiama('DELETE', '/amici/' + id)
}

export function bloccaAmico(id: string) {
  return chiama('POST', '/amici/' + id + '/blocca')
}

/** Propone quanti giorni a settimana studiare insieme. Lo stesso numero proposto dall'altro vuol dire sì. */
export function proponiObiettivo(idAmico: string, giorniSettimana: number) {
  return chiama<Amico>('POST', '/amici/' + idAmico + '/obiettivo', { giorni_settimana: giorniSettimana })
}

/** Rifiuta la proposta dell'altro o ritira la propria. */
export function togliProposta(idAmico: string) {
  return chiama<Amico>('DELETE', '/amici/' + idAmico + '/obiettivo')
}

export function leggiProfilo(id: string) {
  return chiama<Profilo>('GET', '/profilo/' + id)
}

// ---------- Aule ----------

/** La stanza che resta: una per ogni insieme di persone, con i suoi oggetti e i suoi materiali. */
export interface Aula {
  id: string | null // null = la mia, da solo: è così ovunque ci sia un `id_aula`
  tipo: 'solo' | 'amici' | 'gruppo'
  id_gruppo: string | null
  nome: string // solo per i gruppi: le altre le chiama aule.ts
  persone: PersonaVicina[] // ci sono anch'io
  luogo: string // l'ultimo scelto, vuoto se non ci si è mai entrati
  stanza_mese: StanzaMese
  streak: number | null // null per tre o più amici senza gruppo
  fatta_oggi: boolean | null
  codice_stanza: string | null // la chiamata aperta adesso
  dentro: string[] // gli id di chi è collegato in questo momento
  ultima_volta: string | null
  nascosta: boolean // nata di passaggio in una sessione, e per il server mai usata davvero. La toglie solo Aule.tsx
}

/** Prima dove c'è qualcuno, poi la mia, poi dall'ultima usata. */
export function leggiAule() {
  return chiama<Aula[]>('GET', '/aule')
}

/** L'aula di queste persone e me: se c'è già risponde con quella. Errore: non_amici. */
export function apriAula(persone: string[]) {
  return chiama<Aula>('POST', '/aule', { persone })
}

// ---------- Gruppi ----------

export interface PersonaGruppo {
  id: string
  soprannome: string
  avatar: Avatar
  stato: StatoGruppo
  ruolo: RuoloGruppo
}

export type StatoGruppo = 'membro' | 'invitato' | 'richiesta' // richiesta = aspetta il sì di un amministratore
export type RuoloGruppo = 'creatore' | 'amministratore' | 'membro'

export interface Gruppo {
  id: string
  nome: string
  codice: string // per chiedere di entrare; vuoto per chi non è membro
  mascotte: string // un id di mascotte_gruppi.json: il modello è gruppo_<id>.glb
  umore_mascotte: Mascotte // dalla streak del gruppo
  luogo: string // un id di luoghi.json; vuoto finché nessuno sceglie
  prezzo_luogo: number // 0 per la prima scelta
  luogo_gia_cambiato: boolean // il cambio di questo mese è già stato usato
  foto: string // vuota, oppure un codice che cambia a ogni foto nuova: l'immagine la dà leggiFotoGruppo
  id_creatore: string
  mio_stato: StatoGruppo
  mio_ruolo: RuoloGruppo
  persone: PersonaGruppo[] // vuoto per chi ha solo chiesto di entrare
  attivo: boolean // almeno 3 membri: senza, la streak non cresce
  streak: number
  fatta_oggi: boolean
  settimana: Settimana
  stanza_mese: StanzaMese
  id_aula: string | null // null se non sono membro
  codice_stanza: string | null // la stanza del gruppo già aperta. Può essere vuota: chi c'è lo dice leggiStanza
}

export interface NuovoGruppo {
  nome: string // da 2 a 30 caratteri
  mascotte?: string
  giorni_settimana?: number // da 2 a 7, di base 3
  invitati?: string[] // id di amici, al massimo 5
}

/** I miei gruppi, quelli in cui sono invitato e quelli a cui ho chiesto di entrare. */
export function leggiGruppi() {
  return chiama<Gruppo[]>('GET', '/gruppi')
}

/** Errori: nome_non_adatto, troppi_gruppi, non_amici, mascotte_sconosciuta. */
export function creaGruppo(gruppo: NuovoGruppo) {
  return chiama<Gruppo>('POST', '/gruppi', gruppo)
}

/** Con il codice si chiede di entrare: poi decide un amministratore. Chi era già invitato entra subito. */
export function chiediGruppo(codice: string) {
  return chiama<Gruppo>('POST', '/gruppi/entra', { codice })
}

export function accettaInvitoGruppo(id: string) {
  return chiama<Gruppo>('POST', '/gruppi/' + id + '/accetta')
}

/** Per uscire, per rifiutare un invito o per ritirare la propria richiesta. */
export function esciDalGruppo(id: string) {
  return chiama('POST', '/gruppi/' + id + '/esci')
}

export function leggiFotoGruppo(id: string) {
  return chiama<{ immagine: string }>('GET', '/gruppi/' + id + '/foto')
}

// Da qui in giù solo per gli amministratori: agli altri il server risponde `solo_amministratori`

export function invitaNelGruppo(id: string, idAmico: string) {
  return chiama<Gruppo>('POST', '/gruppi/' + id + '/invita', { id_utente: idAmico })
}

export function accettaNelGruppo(id: string, idPersona: string) {
  return chiama<Gruppo>('POST', '/gruppi/' + id + '/persone/' + idPersona + '/accetta')
}

/** Toglie una persona, ritira un invito o rifiuta una richiesta. */
export function togliDalGruppo(id: string, idPersona: string) {
  return chiama<Gruppo>('DELETE', '/gruppi/' + id + '/persone/' + idPersona)
}

export interface ModificheGruppo {
  nome?: string
  mascotte?: string
  giorni_settimana?: number
  foto?: string // data:image/jpeg fino a 100.000 caratteri, quadrata, circa 256 pixel; vuota la toglie
  ricorso?: boolean // chiede il secondo controllo per la foto che il primo ha fermato
}

/** Per la foto gli stessi errori del banner: `foto_fermata` e `foto_rifiutata`. */
export function cambiaGruppo(id: string, modifiche: ModificheGruppo) {
  return chiama<Gruppo>('PATCH', '/gruppi/' + id, modifiche)
}

/**
 * Le monete le paga chi cambia. `prezzo` è quello che ha visto: se intanto è cambiato nessuno paga.
 * Errori: stesso_luogo, prezzo_cambiato, luogo_gia_cambiato, monete_insufficienti.
 */
export function cambiaLuogo(id: string, luogo: string, prezzo: number) {
  return chiama<{ gruppo: Gruppo; monete: number }>('POST', '/gruppi/' + id + '/luogo', { luogo, prezzo })
}

// Solo per il creatore: agli altri il server risponde `solo_creatore`

export function nominaAmministratore(id: string, idPersona: string, amministratore: boolean) {
  return chiama<Gruppo>('PATCH', '/gruppi/' + id + '/persone/' + idPersona, { amministratore })
}

export function eliminaGruppo(id: string) {
  return chiama('DELETE', '/gruppi/' + id)
}

// ---------- Sessioni e progressi ----------

export type Modalita =
  | 'sprint'
  | 'pomodoro'
  | 'flow'
  | 'quiz_round'
  | 'teach_it'
  | 'flashcard_review'
  | 'team_battle'
  | 'exam_sim'
  | 'libera' // si sta insieme e basta: niente timer, niente gioco. Conta come studio da 5 minuti in su

export interface NuovaSessione {
  modalita: Modalita
  id_corso?: string
  minuti_previsti?: number // manca in Open Room, che non ha una durata
  codice_stanza?: string
}

export interface EsitoSessione {
  minuti: number
  monete: number
  dettaglio_monete: { tempo: number; moltiplicatore: number; gruppo: number }
  streak: number
  settimana: Settimana
  pescata_gratis: boolean
}

export type StatoGiorno = 'iniziato' | 'studiato'

export interface MinutiMateria {
  materia: string | null // null = senza un corso
  minuti: number
}

/** Le monete valgono di più ogni mezz'ora studiata nella giornata. */
export interface Moltiplicatore {
  moltiplicatore: number // quello di adesso, es. 1.25. Zero quando per oggi le monete sono finite
  minuti_al_prossimo: number | null // null = è già al massimo
}

export interface Progressi extends Moltiplicatore {
  streak: number
  studiato_oggi: boolean
  settimana: Settimana
  minuti_oggi: number
  obiettivo_minuti: number
  calendario: { giorno: string; minuti: number; stato: StatoGiorno; materie: MinutiMateria[] }[] // i giorni senza niente non ci sono
  per_materia: MinutiMateria[]
  per_modalita: { modalita: Modalita; minuti: number }[]
  mascotte: Mascotte
  premi_nuovi: string[] // i premi della streak appena arrivati, da annunciare
  stanza_mese: StanzaMese
  streak_amici: (PersonaVicina & { streak: number; fatta_oggi: boolean; settimana: Settimana })[]
  kudos_ricevuti: { id_sessione: string; soprannome: string; creato: string }[]
  pescata_gratis: boolean
  regalo_compleanno: boolean // c'è un regalo da aprire nel negozio
}

export interface SessioneAmico {
  id_sessione: string
  id_amico: string
  soprannome: string
  avatar: Avatar
  modalita: Modalita
  corso: string | null
  minuti: number
  finita: string
  kudos: number
  kudos_mio: boolean
}

export function iniziaSessione(sessione: NuovaSessione) {
  return chiama<{ id_sessione: string }>('POST', '/sessioni', sessione)
}

/** Va chiamata ogni 30 secondi: i minuti li conta il server. */
export function battitoSessione(id: string) {
  return chiama<{ minuti: number; minuti_oggi: number; studiato_oggi: boolean } & Moltiplicatore>(
    'POST',
    '/sessioni/' + id + '/battito',
  )
}

export function finisciSessione(id: string) {
  return chiama<EsitoSessione>('POST', '/sessioni/' + id + '/fine')
}

export function leggiProgressi() {
  return chiama<Progressi>('GET', '/progressi')
}

/** I premi nuovi sono stati annunciati: non tornano più in `premi_nuovi`. */
export function premiVisti() {
  return chiama('POST', '/premi/visti')
}

/** Quanti giorni a settimana voglio studiare. Con la streak a zero vale subito, altrimenti da lunedì. */
export function cambiaObiettivoStreak(giorniSettimana: number) {
  return chiama<{ streak: number; fatta_oggi: boolean; settimana: Settimana }>('PATCH', '/streak', {
    giorni_settimana: giorniSettimana,
  })
}

/** Le sessioni finite dagli amici, dalla più recente. */
export function leggiAttivita() {
  return chiama<SessioneAmico[]>('GET', '/attivita')
}

export function mandaKudos(idSessione: string) {
  return chiama('POST', '/attivita/' + idSessione + '/kudos')
}

// ---------- Negozio e pesca ----------

export type Rarita = Pescabile | 'compleanno' | 'premio'

/** Quello che può uscire dall'acqua e dai pacchetti: i regali di compleanno e i premi della streak no. */
export type Pescabile = 'comune' | 'non_comune' | 'raro' | 'epico' | 'leggendario' | 'segreto'

/** Le cose che ha solo Sid. */
// un completo sono pantaloncini e scarpe insieme: così si compra, ma si mettono uno per uno
export type PostoDiSid = 'stile' | 'fiamma' | 'effetto' | 'completo' | 'pantaloncini' | 'scarpe'

// La stessa forma ha web/src/catalogo.json
export interface Oggetto {
  id: string
  nome: string
  posto: 'testa' | 'viso' | 'corpo' | 'mano' | 'schiena' | 'banner' | PostoDiSid
  rarita: Rarita
  prezzo: number | null // null = non si compra, si trova soltanto
  gratis: boolean
  giorni?: number // i premi: dopo quanti giorni di streak arrivano
  anche_sid?: boolean // sta bene pure a Sid
}

export interface Negozio {
  oggetti: Oggetto[]
  posseduti: string[]
  monete: number
}

export interface Pesca {
  probabilita: Pacchetto['probabilita']
  prezzo: number
  gratis_disponibile: boolean
  mancano_alla_garanzia: number // 1 = la prossima è almeno rara di sicuro
}

/** Una cosa uscita dall'acqua o da un pacchetto. */
export interface CosaUscita {
  tipo: 'oggetto' | 'monete'
  rarita: Rarita | null
  oggetto: Oggetto | null
  doppione: boolean
  monete: number // quelle uscite, o rese per il doppione
}

export interface Pescata extends CosaUscita {
  saldo: number // quante monete si hanno adesso
  mancano_alla_garanzia: number
}

export type TipoPacchetto = 'piccolo' | 'grande' | 'raro' | 'missione' | 'scelta'

export interface Pacchetto {
  tipo: TipoPacchetto
  prezzo: number | null // null = non si compra, si trova soltanto
  quanti: number
  si_sceglie: boolean // escono in tre, se ne tiene uno
  probabilita: Record<Pescabile | 'monete', number> // per cento, per ogni cosa che esce
  garantito: Rarita | null // almeno una cosa di questa rarità, o migliore
  probabilita_scelta: number // per cento: quante volte dentro c'è anche un pacchetto "scelta"
}

/** Tre oggetti tra cui tenerne uno. Resta lì finché non si decide. */
export interface DaScegliere {
  id: string
  oggetti: { oggetto: Oggetto; rarita: Rarita; posseduto: boolean }[]
}

export interface Missione {
  ore: number // di studio, in tutto
  tipo: TipoPacchetto
  fatta: boolean
  aperta: boolean
}

export interface Pacchetti {
  pacchetti: Pacchetto[]
  da_scegliere: DaScegliere[]
  missioni: Missione[]
  ore: number // studiate finora
}

export interface Apertura {
  tipo: TipoPacchetto
  pescate: CosaUscita[]
  da_scegliere: DaScegliere | null
  saldo: number
}

export function leggiNegozio() {
  return chiama<Negozio>('GET', '/negozio')
}

export function compraOggetto(idOggetto: string) {
  return chiama<{ posseduti: string[]; monete: number }>('POST', '/negozio/compra', { id_oggetto: idOggetto })
}

export function leggiPesca() {
  return chiama<Pesca>('GET', '/pesca')
}

export function pesca(gratis: boolean) {
  return chiama<Pescata>('POST', '/pesca', { gratis })
}

export function leggiPacchetti() {
  return chiama<Pacchetti>('GET', '/pacchetti')
}

export function compraPacchetto(tipo: TipoPacchetto) {
  return chiama<Apertura>('POST', '/pacchetti/' + tipo + '/compra')
}

export function apriMissione(ore: number) {
  return chiama<Apertura>('POST', '/missioni/' + ore + '/apri')
}

/** Il regalo di compleanno: uno all'anno, solo quel giorno. */
export function apriRegalo() {
  return chiama<{ oggetto: Oggetto }>('POST', '/compleanno')
}

export function tieniUno(idScelta: string, idOggetto: string) {
  return chiama<CosaUscita & { saldo: number }>('POST', '/scelte/' + idScelta, { oggetto: idOggetto })
}

// ---------- Documenti e AI ----------

export interface Documento {
  id: string
  id_aula: string | null // null = è solo mio
  id_corso: string | null
  titolo: string
  pronto: boolean // finché non lo è, i compagni non lo vedono
  creato: string
  caricato_da: string // soprannome
  pagine: number
  materiali: TipoMateriale[] // quelli che ci sono già
  posso_toglierlo: boolean
}

export type TipoMateriale = 'mappa' | 'schema' | 'flashcard' | 'quiz'

export interface Scambio {
  domanda: string
  risposta: string
}

export interface RispostaDocumento {
  risposta: string
  citazioni: { pagina: number; frase: string }[]
  trovata: boolean
  pericolo?: boolean // come in RispostaConsigliere. Manca nelle risposte salvate prima del 24/12
}

export interface Mappa {
  nodi: { id: string; testo: string; pagina: number | null }[] // null nelle idee scritte a mano
  archi: { da: string; a: string; relazione: string }[]
}

export interface Schema {
  punti: { testo: string; pagina: number; figli: { testo: string; pagina: number }[] }[]
}

export interface Flashcard {
  carte: { id: string; fronte: string; retro: string; pagina: number }[]
}

export interface Quiz {
  // `giusta` è la posizione in `scelte`, da 0
  domande: {
    id: string
    testo: string
    scelte: string[]
    giusta: number
    spiegazione: string
    pagina: number
  }[]
}

export interface Materiali {
  mappa: Mappa | null
  schema: Schema | null
  flashcard: Flashcard | null
  quiz: Quiz | null
}

export function leggiStatoAI() {
  return chiama<{ accesa: boolean; quota_finita: boolean }>('GET', '/ai/stato')
}

export function leggiDocumenti() {
  return chiama<Documento[]>('GET', '/documenti')
}

/** Lo vede e lo interroga chi è di quell'aula. */
export function creaDocumento(titolo: string, idAula: string | null) {
  return chiama<{ id: string }>('POST', '/documenti', { titolo, id_aula: idAula })
}

/** Il PDF resta nel browser: al server va il testo, o l'immagine se la pagina è una scansione. */
export function mandaPagina(id: string, numero: number, pagina: { testo: string } | { immagine: string }) {
  return chiama('PUT', '/documenti/' + id + '/pagine/' + numero, pagina)
}

/** Il testo di una pagina citata, per chi non ha il PDF perché l'ha caricato un compagno. */
export function leggiPagina(id: string, numero: number) {
  return chiama<{ numero: number; testo: string }>('GET', '/documenti/' + id + '/pagine/' + numero)
}

export function chiudiDocumento(id: string) {
  return chiama<{ id: string; pagine: number }>('POST', '/documenti/' + id + '/pronto')
}

export function eliminaDocumento(id: string) {
  return chiama('DELETE', '/documenti/' + id)
}

export function chiediAlDocumento(id: string, domanda: string, precedenti: Scambio[] = []) {
  return chiama<RispostaDocumento>('POST', '/documenti/' + id + '/domanda', { domanda, precedenti })
}

/**
 * Es. `const quiz = (await generaMateriale(id, 'quiz')) as Quiz`
 * Con l'errore `in_preparazione` lo sta già creando un compagno: dopo qualche secondo è in `leggiMateriali`.
 */
export function generaMateriale(id: string, tipo: TipoMateriale) {
  return chiama<Mappa | Schema | Flashcard | Quiz>('POST', '/documenti/' + id + '/genera', { tipo })
}

export function leggiMateriali(id: string) {
  return chiama<Materiali>('GET', '/documenti/' + id + '/materiali')
}

// ---------- Mazzi e ripasso ----------

export interface Mazzo {
  id: string
  id_aula: string | null
  nome: string
  id_corso: string | null
  id_documento: string | null
  carte: number
  da_ripassare: number // sempre le mie: in un'aula le carte sono uguali per tutti, i progressi no
  posso_cambiarlo: boolean
}

export interface Carta {
  id: string
  fronte: string
  retro: string
  pagina: number | null
  scatola: number
}

export interface MazzoAperto {
  id: string
  id_aula: string | null
  nome: string
  id_corso: string | null
  id_documento: string | null
  carte: (Carta & { scade: string })[]
  posso_cambiarlo: boolean
}

export interface CartaDaRipassare extends Carta {
  id_mazzo: string
  nome_mazzo: string
}

export function leggiMazzi() {
  return chiama<Mazzo[]>('GET', '/mazzi')
}

/** Lo vede e lo ripassa chi è di quell'aula, ognuno con i suoi progressi. */
export function creaMazzo(nome: string, idAula: string | null) {
  return chiama<{ id: string }>('POST', '/mazzi', { nome, id_aula: idAula })
}

export function apriMazzo(id: string) {
  return chiama<MazzoAperto>('GET', '/mazzi/' + id)
}

export function eliminaMazzo(id: string) {
  return chiama('DELETE', '/mazzi/' + id)
}

export function creaCarta(idMazzo: string, fronte: string, retro: string) {
  return chiama<{ id: string }>('POST', '/mazzi/' + idMazzo + '/carte', { fronte, retro })
}

export function eliminaCarta(id: string) {
  return chiama('DELETE', '/carte/' + id)
}

/** Le carte da rivedere oggi; senza mazzo le prende da tutti. */
export function leggiRipasso(idMazzo = '') {
  return chiama<{ carte: CartaDaRipassare[] }>('GET', '/ripasso?id_mazzo=' + idMazzo)
}

export function votaCarta(id: string, voto: 'again' | 'hard' | 'good' | 'easy') {
  return chiama<{ scatola: number; scade: string; giorni: number }>('POST', '/carte/' + id + '/voto', {
    voto,
  })
}

// ---------- Mappe fatte a mano ----------

export interface MappaMia {
  id: string
  id_aula: string | null
  id_corso: string | null
  nome: string
  modificata: string
  creata_da: string // soprannome
  posso_cambiarla: boolean
}

export interface MappaAperta {
  id: string
  id_aula: string | null
  id_corso: string | null
  nome: string
  modificata: string
  posso_cambiarla: boolean
  mappa: Mappa
}

export function leggiMappe() {
  return chiama<MappaMia[]>('GET', '/mappe')
}

export function creaMappa(nome: string, idAula: string | null, mappa: Mappa) {
  return chiama<{ id: string }>('POST', '/mappe', { nome, id_aula: idAula, mappa })
}

export function apriMappa(id: string) {
  return chiama<MappaAperta>('GET', '/mappe/' + id)
}

/** Con `mappa` si manda sempre tutto il disegno. */
export function cambiaMappa(id: string, modifica: { nome?: string; mappa?: Mappa }) {
  return chiama('PATCH', '/mappe/' + id, modifica)
}

export function eliminaMappa(id: string) {
  return chiama('DELETE', '/mappe/' + id)
}

// ---------- Consigliere e prova senza account ----------

export interface RispostaConsigliere {
  risposta: string
  fonti: { titolo: string; autori: string; anno: number; indirizzo: string }[]
  modalita: Modalita | null // quella che consiglia
  pericolo: boolean // lo studente sta male: la risposta va messa in evidenza, senza animazioni di gioco
}

export interface Prova {
  pagine: string[] // il testo di ogni pagina, massimo 10
  domanda?: string
  controllo_robot: string
  codice_giudici?: string
}

export function chiediAlConsigliere(domanda: string, precedenti: Scambio[] = []) {
  return chiama<RispostaConsigliere>('POST', '/consigliere', { domanda, precedenti })
}

/** Risponde come la funzione vera, es. `prova<Quiz>('quiz', dati)`. */
export function prova<Risposta>(funzione: string, dati: Prova) {
  return chiama<Risposta>('POST', '/prova/' + funzione, dati)
}

// ---------- Stanze ----------

export interface ImpostazioniStanza {
  minuti?: number
  minuti_riposo?: number
  giri?: number
  secondi_domanda?: number
  minuti_spiega?: number
  minuti_domande?: number
  esame?: string // id di leggiEsami
  tempo_extra?: '1' | '1.5' | '2'
  pause_libere?: boolean
}

export interface NuovaStanza {
  nome: string
  modalita: Modalita
  luogo?: string // un id di luoghi.json. Nell'aula di un gruppo vale quello del gruppo
  id_corso?: string
  id_aula?: string | null // null = da solo
  impostazioni?: ImpostazioniStanza
}

export type Ruolo = 'host' | 'teacher' | 'student'
export type Permesso = 'lavagna' | 'schermo' | 'scrivi_su_schermo'

// Quello che una persona tiene in mano. L'immagine delle foto arriva a parte, nel messaggio `mostra`
export interface CosaMostrata {
  cosa: 'foto' | 'video' | 'cartello' | 'schermo'
  testo: string
  dal_vivo: boolean
}

export type Fase =
  | 'attesa' // non ancora partito
  | 'focus'
  | 'riposo'
  | 'spiega'
  | 'domande'
  | 'domanda'
  | 'risposta'
  | 'fronte'
  | 'retro'
  | 'esame'
  | 'fine'

export interface Timer {
  fase: Fase
  titolo: string
  giro: number
  giri: number
  iniziata: string | null
  finisce: string | null // null = senza limite
  in_pausa: boolean
  in_pausa_da: string | null
}

export interface PersonaStanza {
  id: string
  soprannome: string
  avatar: Avatar
  ruolo: Ruolo
  mano_alzata: boolean
  permessi: Permesso[]
  mostra: CosaMostrata | null
  collegato: boolean // false = è caduto, gli si tiene il posto per qualche minuto
  in_chiamata: boolean
  rispondi_entro: string | null // ora entro cui rispondere a "Still here?"
  assente: boolean // non ha risposto: è fuori dalla chiamata e il suo tempo non conta, finché non manda `ci_sono`
}

export interface StatoStanza {
  codice: string
  nome: string
  modalita: Modalita
  luogo: string
  id_corso: string | null
  id_aula: string | null // null = sono da solo. Cambia quando si aggiunge qualcuno
  id_gruppo: string | null
  impostazioni: ImpostazioniStanza
  ora: string // ora del server, per far andare i timer uguali su tutti gli schermi
  persone: PersonaStanza[]
  inviti: PersonaVicina[] // a chi sta squillando. Se uno sparisce e non entra, non risponde o ha rifiutato
  coda_mani: string[]
  turno: string | null
  richieste: { id_utente: string; cosa: Permesso }[] // permessi chiesti e non ancora decisi
  timer: Timer
  foglio: number // la pagina della lavagna aperta per tutti
  fogli: number // quante sono
  gioco: GiocoQuiz | GiocoCarte | GiocoSpiega | Record<string, never> // dipende dalla modalità
  stanza_mese: StanzaMese | null // gli oggetti nella scena, uguali per tutti. null solo nel primo istante
}

// Quiz Round e Team Battle
export interface GiocoQuiz {
  numero: number
  totale: number
  domanda: { testo: string; scelte: string[] } | null
  turno: string | null // a chi tocca la domanda
  hanno_risposto: string[]
  punti: Record<string, number> // chi manca vale 0
  giuste: Record<string, number>
  squadre: Record<string, 'A' | 'B'>
  punti_squadre: { A: number; B: number }
  esito: { giusta: number; spiegazione: string | null; scelte: Record<string, number> } | null // solo in fase `risposta`
}

// Flashcard Review
export interface GiocoCarte {
  numero: number
  totale: number
  carta: { id: string; fronte: string; retro: string | null } | null
  hanno_girato: string[]
  hanno_votato: string[]
}

// Teach It
export interface GiocoSpiega {
  chi: string | null
  argomenti: Record<string, string>
  prossimi: string[]
}

export interface Esame {
  id: string
  nome: string
  sezioni: { titolo: string; minuti: number; riposo: boolean }[]
}

export interface RiassuntoStanza {
  codice: string
  nome: string
  modalita: Modalita
  luogo: string
  id_corso: string | null
  id_aula: string | null // null = sono da solo. Cambia quando si aggiunge qualcuno
  id_gruppo: string | null
  impostazioni: ImpostazioniStanza
  persone: { soprannome: string; avatar: Avatar; ruolo: Ruolo }[]
  posti_liberi: number
}

/** Errori: nome_non_adatto, gruppo_sconosciuto. */
export function creaStanza(stanza: NuovaStanza) {
  return chiama<{ codice: string }>('POST', '/stanze', stanza)
}

/** Il riassunto da mostrare prima di entrare. */
export function leggiStanza(codice: string) {
  return chiama<RiassuntoStanza>('GET', '/stanze/' + encodeURIComponent(codice))
}

// Una chiamata a un amico è una stanza normale: si crea, si entra e poi si invita
export interface Invito {
  codice: string
  nome: string
  modalita: Modalita
  luogo: string
  da: PersonaVicina
  persone: { soprannome: string; avatar: Avatar; ruolo: Ruolo }[]
  scade_tra: number // secondi
}

/**
 * Fa squillare fino a 5 amici, o chiunque sia nel gruppo se la stanza è di un gruppo. Solo da dentro la stanza.
 * Errori: permesso_negato, non_amici, allontanato, stanza_piena, troppo_veloce (stessa persona entro 5 secondi).
 */
export function invitaInStanza(codice: string, idAmici: string[]) {
  return chiama('POST', '/stanze/' + codice + '/invita', { id_amici: idAmici })
}

/** Le chiamate che squillano per me. Per accettarne una basta entrare nella stanza. */
export function leggiInviti() {
  return chiama<Invito[]>('GET', '/inviti')
}

export function rifiutaInvito(codice: string) {
  return chiama('DELETE', '/inviti/' + codice)
}

/** Gli esami con i tempi ufficiali tra cui scegliere in Exam Sim. */
export function leggiEsami() {
  return chiama<Esame[]>('GET', '/esami')
}

// ---------- Lavagna ----------

export type Punto = number[] // [x, y] da 0 a 1 rispetto al foglio; con la penna c'è anche la pressione, [x, y, p]

export const MASSIMO_FOGLI = 20 // quante pagine tiene la lavagna
export const FOGLIO_SCHERMO = 0 // il foglio trasparente sopra lo schermo condiviso; le pagine partono da 1

export type StrumentoTratto = 'penna' | 'evidenziatore' | 'linea' | 'rettangolo' | 'cerchio'

export interface Tratto {
  foglio: number
  id: string // al massimo 40 tra lettere, numeri e trattini
  strumento: StrumentoTratto
  colore: string
  spessore: number // da 0 a 1 rispetto alla larghezza del foglio
  punti: Punto[]
  da: string // id di chi scrive
  aggiornato?: number // quando sono arrivati gli ultimi punti: lo mette aggiornaTratti, non viaggia in rete
}

export type MessaggioLavagna =
  | ({ tipo: 'tratto' } & Tratto)
  | { tipo: 'cancella_tratto'; foglio: number; id: string }
  | { tipo: 'pulisci'; foglio: number }
  | { tipo: 'foglio'; foglio: number; sfondo: string | null; tratti: Omit<Tratto, 'foglio'>[] }

/** La lavagna dopo un messaggio. Vale per quelli degli altri, per i propri e per quelli rimasti in coda. */
export function aggiornaTratti(tratti: Tratto[], messaggio: MessaggioLavagna): Tratto[] {
  const nuovi: Tratto[] = []

  if (messaggio.tipo === 'foglio') {
    // il contenuto intero di una pagina. Delle pagine chiuse il server non manda le modifiche, quindi si buttano;
    // il foglio sopra lo schermo condiviso invece vive per conto suo
    const schermo = messaggio.foglio === FOGLIO_SCHERMO
    for (const tratto of tratti) {
      const eraSchermo = tratto.foglio === FOGLIO_SCHERMO
      if (eraSchermo !== schermo) {
        nuovi.push(tratto)
      }
    }
    for (const tratto of messaggio.tratti) {
      nuovi.push({ ...tratto, foglio: messaggio.foglio })
    }
    return nuovi
  }

  if (messaggio.tipo === 'tratto') {
    const arrivato = { ...messaggio, aggiornato: Date.now() }
    let trovato = false
    for (const tratto of tratti) {
      if (tratto.id === arrivato.id) {
        // un tratto viaggia a pezzi: stesso id vuol dire punti da aggiungere in fondo
        const punti = tratto.punti.concat(arrivato.punti)
        nuovi.push({ ...tratto, punti, aggiornato: arrivato.aggiornato })
        trovato = true
      } else {
        nuovi.push(tratto)
      }
    }
    if (!trovato) {
      nuovi.push(arrivato)
    }
    return nuovi
  }

  for (const tratto of tratti) {
    const daTogliere =
      tratto.foglio === messaggio.foglio && (messaggio.tipo === 'pulisci' || tratto.id === messaggio.id)
    if (!daTogliere) {
      nuovi.push(tratto)
    }
  }
  return nuovi
}

// ---------- Canale della stanza ----------

// quello che il sito può mandare: tipo -> campi
export interface MessaggiSito {
  esci: object
  chat: { testo: string }
  reazione: { nome: string }
  mano: { alzata: boolean }
  passa_turno: { id_utente: string | null }
  ruolo: { id_utente: string; ruolo: Ruolo }
  allontana: { id_utente: string }
  chiedi_permesso: { cosa: Permesso }
  rispondi_permesso: { id_utente: string; cosa: Permesso; concesso: boolean }
  togli_permesso: { id_utente: string; cosa: Permesso }
  // sfondo assente = resta, null = si toglie. tutti = da adesso ci scrivono tutti, anche chi entra dopo
  foglio: { foglio: number; sfondo?: string | null; tutti?: boolean }
  tratto: Tratto
  cancella_tratto: { foglio: number; id: string }
  pulisci: { foglio: number }
  timer: { azione: 'avvia' | 'pausa' | 'salta' }
  modalita: { modalita: Modalita; impostazioni?: ImpostazioniStanza } // solo l'host, in `attesa` o a `fine`
  mostra: { cosa: CosaMostrata['cosa'] | 'niente'; immagine?: string; testo?: string; dal_vivo?: boolean }
  gioco: { azione: string; [campo: string]: unknown }
  voce: object // chiede un token fresco per la chiamata: dura 2 minuti
  voce_collegata: object
  ci_sono: object // la risposta a "Still here?"
}

export interface AccessoChiamata {
  indirizzo: string
  token: string
}

// quello che può arrivare
export interface MessaggiServer {
  benvenuto: { stato: StatoStanza; livekit: AccessoChiamata | null } // livekit null = la stanza è senza voce
  stato: { stato: StatoStanza }
  foglio: { tipo: 'foglio'; foglio: number; sfondo: string | null; tratti: Omit<Tratto, 'foglio'>[] }
  tratto: { tipo: 'tratto' } & Tratto // si passa così com'è ad aggiornaTratti, come gli altri tre
  cancella_tratto: { tipo: 'cancella_tratto'; foglio: number; id: string; da: string }
  pulisci: { tipo: 'pulisci'; foglio: number; da: string }
  chat: { da: string; testo: string }
  reazione: { da: string; nome: string }
  mostra: { da: string; cosa: 'foto'; immagine: string } // solo le foto: il resto è in stato.persone
  voce: { livekit: AccessoChiamata }
  sessione_finita: { presenti: string[] } // da qui in poi si può chiamare finisciSessione
  uscito: { id_utente: string } // se n'è andato da solo. Per chi è stato mandato via non arriva niente
  errore: { codice: string; messaggio: string }
  collegamento: { stato: StatoCanale } // questo non viene dal server: lo manda il Canale quando cambia stato
}

export type StatoCanale =
  | 'collegamento' // primo tentativo
  | 'collegato'
  | 'rientro' // caduto, riprova da solo
  | 'rifiutato' // il server non ci vuole: il motivo è nell'ultimo messaggio `errore`
  | 'chiuso' // siamo usciti noi

// Secondi tra un tentativo e l'altro, poi sempre 3: il posto in stanza resta nostro per 3 minuti
const ATTESE = [1, 2, 3]
const CHIUSURA_DEFINITIVA = 4000 // numero con cui il server dice "non riprovare"
// Mano e reazioni dopo una caduta non hanno più senso. La chat torna indietro a chi l'ha scritta:
// il server ne accetta una ogni mezzo secondo, quindi una fila intera andrebbe persa senza avvisare.
// `voce` sì: con una pagina grande sulla lavagna, chi entra vede "Join call" prima che il collegamento sia pronto
const DA_NON_PERDERE = ['tratto', 'cancella_tratto', 'pulisci', 'voce']
const MASSIMO_CODA = 1000

/**
 * Il collegamento sempre aperto con una stanza. Ognuno si usa una volta: dopo `chiudi` se ne crea un altro.
 *
 *   const canale = new Canale('ROCKET-42')
 *   canale.ascolta('chat', (messaggio) => ...)
 *   canale.invia('chat', { testo: 'Hi!' })
 *   canale.chiudi()
 */
export class Canale {
  stato: StatoCanale = 'collegamento'
  // Messaggi da mandare appena si rientra. Quando arriva il primo `foglio` sono ancora qui: chi tiene i tratti
  // riparte da quelli del server e poi ci applica questi, altrimenti il lavoro fatto da scollegati sparisce.
  coda: any[] = []

  private indirizzo: string
  private socket: WebSocket | null = null
  private tentativi = 0
  private sveglia = 0
  private ascoltatori: { tipo: string; funzione: (messaggio: any) => void }[] = []

  constructor(codice: string) {
    let base = SERVER
    if (base === '') {
      base = location.origin
    }
    // http diventa ws, https diventa wss
    this.indirizzo = base.replace('http', 'ws') + '/api/stanze/' + encodeURIComponent(codice) + '/canale'
    this.collega()
  }

  /** Restituisce la funzione per smettere di ascoltare. */
  ascolta<Tipo extends keyof MessaggiServer>(
    tipo: Tipo,
    funzione: (messaggio: MessaggiServer[Tipo]) => void,
  ) {
    const ascoltatore = { tipo, funzione }
    this.ascoltatori.push(ascoltatore)
    return () => {
      this.ascoltatori = this.ascoltatori.filter((altro) => altro !== ascoltatore)
    }
  }

  /** Restituisce false se il messaggio è andato perso perché siamo scollegati. */
  invia<Tipo extends keyof MessaggiSito>(tipo: Tipo, campi: MessaggiSito[Tipo]): boolean {
    const messaggio = { tipo, ...campi }
    if (this.stato === 'collegato' && this.socket?.readyState === WebSocket.OPEN) {
      this.socket.send(JSON.stringify(messaggio))
      return true
    }
    const finito = this.stato === 'rifiutato' || this.stato === 'chiuso'
    if (finito || !DA_NON_PERDERE.includes(tipo) || this.coda.length >= MASSIMO_CODA) {
      return false
    }
    this.coda.push(messaggio)
    return true
  }

  /** Uscita voluta: `esci` libera subito il posto, invece di tenerlo per chi è caduto. */
  chiudi() {
    this.invia('esci', {})
    this.cambiaStato('chiuso')
    clearTimeout(this.sveglia)
    this.socket?.close()
  }

  private collega() {
    const socket = new WebSocket(this.indirizzo)
    this.socket = socket

    socket.onopen = () => {
      socket.send(JSON.stringify({ tipo: 'entra', token }))
    }

    socket.onmessage = (evento) => {
      const messaggio = JSON.parse(evento.data)
      this.avvisa(messaggio)
      // all'ingresso il server manda `benvenuto`, le foto, la lavagna e per ultimo `stato`: solo lì si è pronti
      if (messaggio.tipo === 'stato' && this.stato !== 'collegato') {
        this.tentativi = 0
        for (const arretrato of this.coda) {
          socket.send(JSON.stringify(arretrato))
        }
        this.coda = []
        this.cambiaStato('collegato')
      }
    }

    // scatta sia quando il canale cade sia quando non si riesce ad aprirlo
    socket.onclose = (evento) => {
      if (this.stato === 'chiuso') {
        return
      }
      if (evento.code === CHIUSURA_DEFINITIVA) {
        this.cambiaStato('rifiutato')
        return
      }
      this.cambiaStato('rientro')
      const posizione = Math.min(this.tentativi, ATTESE.length - 1)
      this.tentativi = this.tentativi + 1
      this.sveglia = setTimeout(() => this.collega(), ATTESE[posizione] * 1000)
    }
  }

  private cambiaStato(nuovo: StatoCanale) {
    this.stato = nuovo
    this.avvisa({ tipo: 'collegamento', stato: nuovo })
  }

  private avvisa(messaggio: any) {
    for (const ascoltatore of this.ascoltatori) {
      if (ascoltatore.tipo === messaggio.tipo) {
        ascoltatore.funzione(messaggio)
      }
    }
  }
}

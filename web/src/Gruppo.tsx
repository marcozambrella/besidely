// Un gruppo: la sua mascotte e le persone sul ripiano, dentro il luogo che hanno scelto.
// Toccando la mascotte si apre la scheda del gruppo, toccando una persona la sua.
import { useCallback, useEffect, useState } from 'react'
import type { ChangeEvent, SubmitEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import {
  accettaNelGruppo,
  cambiaGruppo,
  cambiaLuogo,
  creaStanza,
  eliminaGruppo,
  ErroreServer,
  esciDalGruppo,
  invitaNelGruppo,
  leggiAmici,
  leggiGruppi,
  leggiStanza,
  nominaAmministratore,
  togliDalGruppo,
} from './api.ts'
import type { Amico, Gruppo as DatiGruppo, PersonaGruppo } from './api.ts'
import { FotoGruppo, SceltaMascotte } from './Gruppi.tsx'
import { Codice, Fiamma, Finestra, FotoFermata, Icona, Scelta, Scena } from './Pezzi.tsx'
import { Ritratto } from './Ritratto.tsx'
import { RitrattoVivo } from './RitrattoVivo.tsx'
import { StanzaMese } from './StanzaMese.tsx'
import { useUtente } from './contesto.ts'
import { preparaImmagine } from './immagini.ts'
import luoghi from './luoghi.json'
import { useStrada } from './strada.ts'
import { invitoGruppo, messaggioDi, quantiMembri, VOCI_GIORNI } from './testi.ts'

const LUOGO_INIZIALE = 'gaming' // finché nessuno sceglie: è lo stesso che usa il server per la stanza

const POSTI = 6

// Sul ripiano: prima chi aspetta una risposta, poi i membri per ruolo, in fondo gli invitati
const ORDINE_STATI = { richiesta: 0, membro: 1, invitato: 2 }
const ORDINE_RUOLI = { creatore: 0, amministratore: 1, membro: 2 }

function inOrdine(persone: PersonaGruppo[]): PersonaGruppo[] {
  return persone.toSorted((una, altra) => {
    if (una.stato !== altra.stato) {
      return ORDINE_STATI[una.stato] - ORDINE_STATI[altra.stato]
    }
    return ORDINE_RUOLI[una.ruolo] - ORDINE_RUOLI[altra.ruolo]
  })
}

const RUOLI = { creatore: 'Created the group', amministratore: 'Admin', membro: 'Member' }

type Aperta = 'scheda' | 'luogo' | 'invita' | { persona: string } | null

export default function Gruppo() {
  const { id } = useParams()
  const vai = useNavigate()
  const { utente } = useUtente()
  const { entra } = useStrada()
  const [gruppo, setGruppo] = useState<DatiGruppo | null>(null)
  const [apro, setApro] = useState(false) // sta aprendo la stanza
  const [amici, setAmici] = useState<Amico[]>([])
  const [aperta, setAperta] = useState<Aperta>(null)
  const [errore, setErrore] = useState('')

  const carica = useCallback(async () => {
    try {
      const [gruppi, elenco] = await Promise.all([leggiGruppi(), leggiAmici()])
      const mio = gruppi.find((altro) => altro.id === id && altro.mio_stato === 'membro')
      if (mio === undefined) {
        vai('/groups', { replace: true }) // non ne faccio più parte
        return
      }
      setGruppo(mio)
      setAmici(elenco)
      setErrore('')
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }, [id, vai])

  useEffect(() => {
    const primo = setTimeout(carica, 0)
    const giro = setInterval(carica, 60_000)
    return () => {
      clearTimeout(primo)
      clearInterval(giro)
    }
  }, [carica])

  /** Le azioni degli amministratori rispondono tutte con il gruppo cambiato. */
  async function fai(azione: Promise<DatiGruppo>) {
    try {
      setGruppo(await azione)
      setErrore('')
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }

  /** Entra nella stanza del gruppo. Se dentro non c'è ancora nessuno, chiama tutti gli altri. */
  async function studiaInsieme(insieme: DatiGruppo) {
    setApro(true)
    setErrore('')
    try {
      // un gruppo ha una stanza sola: se è già aperta, il server dà il codice di quella
      const { codice } = await creaStanza({
        nome: insieme.nome,
        modalita: 'libera',
        id_aula: insieme.id_aula,
      })
      const { persone } = await leggiStanza(codice)
      const chiama = []
      for (const altra of insieme.persone) {
        if (persone.length === 0 && altra.stato === 'membro' && altra.id !== utente.id) {
          chiama.push(altra.id)
        }
      }
      entra(codice, { inVoce: true, chiama })
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
      setApro(false)
    }
  }

  const indietro = (
    <Link className="chiudi" to="/groups" replace aria-label="Back to groups">
      <Icona disegno="M15 5l-7 7 7 7" />
    </Link>
  )
  if (gruppo === null) {
    return (
      <Scena luogo={LUOGO_INIZIALE} titolo="Group" prima={indietro} posti={1}>
        {errore !== '' && (
          <p className="errore avviso" role="alert">
            {errore}
          </p>
        )}
        <ul className="mensola" />
      </Scena>
    )
  }

  const comando = gruppo.mio_ruolo !== 'membro'
  const inGruppo = gruppo.persone.filter((altra) => altra.stato !== 'richiesta')
  const liberi = POSTI - inGruppo.length // le richieste non occupano posti
  let posti = 1 + gruppo.persone.length // la mascotte e le persone
  if (comando && liberi > 0) {
    posti += 1
  }
  let persona: PersonaGruppo | undefined
  if (aperta !== null && typeof aperta === 'object') {
    persona = gruppo.persone.find((altra) => altra.id === aperta.persona)
  }

  return (
    <Scena
      luogo={gruppo.luogo === '' ? LUOGO_INIZIALE : gruppo.luogo}
      titolo={gruppo.nome}
      prima={indietro}
      posti={posti}
      accanto={
        <>
          <button className="bottone sole" disabled={apro} onClick={() => studiaInsieme(gruppo)}>
            Study together
          </button>
          {comando && (
            <button className="bottone chiaro" onClick={() => setAperta('luogo')}>
              {gruppo.luogo === '' ? 'Pick a place' : 'Change place'}
            </button>
          )}
        </>
      }
    >
      {errore !== '' && (
        <p className="errore avviso" role="alert">
          {errore}
        </p>
      )}
      <ul className="mensola">
        <li className="posto">
          <div className="figura">
            <Ritratto
              soggetto={{ mascotte: gruppo.mascotte, livello: gruppo.umore_mascotte.livello }}
              nome={gruppo.nome}
            />
            {gruppo.foto !== '' && <FotoGruppo gruppo={gruppo} />}
            <Fiamma streak={gruppo.streak} settimana={gruppo.settimana} />
          </div>
          <div className="etichetta">
            <button className="apri nome" onClick={() => setAperta('scheda')}>
              {comando ? 'Group settings' : 'About this group'}
            </button>
            <span className="stato">
              {gruppo.settimana.fatti} of {gruppo.settimana.obiettivo} days this week
            </span>
          </div>
        </li>

        {inOrdine(gruppo.persone).map((altra) => (
          <li className={altra.stato === 'membro' ? 'posto' : 'posto offline'} key={altra.id}>
            <div className="figura">
              {altra.stato === 'richiesta' && <span className="bandierina">Wants to join</span>}
              <RitrattoVivo avatar={altra.avatar} nome={altra.soprannome} />
            </div>
            {altra.stato === 'richiesta' ? (
              <div className="etichetta">
                <strong className="nome">{altra.soprannome}</strong>
                <div className="fila">
                  <button
                    className="bottone sole piccolo"
                    onClick={() => fai(accettaNelGruppo(gruppo.id, altra.id))}
                  >
                    Let in
                  </button>
                  <button
                    className="bottone chiaro piccolo"
                    onClick={() => fai(togliDalGruppo(gruppo.id, altra.id))}
                  >
                    Decline
                  </button>
                </div>
              </div>
            ) : (
              <div className="etichetta">
                <button className="apri nome" onClick={() => setAperta({ persona: altra.id })}>
                  {altra.soprannome}
                  {altra.id === utente.id && ' (you)'}
                </button>
                <span className="stato">
                  {altra.stato === 'invitato' ? "Hasn't answered yet" : RUOLI[altra.ruolo]}
                </span>
              </div>
            )}
          </li>
        ))}

        {comando && liberi > 0 && (
          <li className="posto">
            <div className="figura">
              <span className="posto-libero">
                <Icona disegno="M12 4v16M4 12h16" />
              </span>
            </div>
            <div className="etichetta">
              <button className="apri nome" onClick={() => setAperta('invita')}>
                Invite a friend
              </button>
              <span className="stato">{liberi === 1 ? '1 spot left' : liberi + ' spots left'}</span>
            </div>
          </li>
        )}
      </ul>

      {aperta === 'scheda' && (
        <FinestraScheda gruppo={gruppo} cambiato={setGruppo} chiudi={() => setAperta(null)} />
      )}
      {aperta === 'luogo' && (
        <FinestraLuogo gruppo={gruppo} cambiato={setGruppo} chiudi={() => setAperta(null)} />
      )}
      {aperta === 'invita' && (
        <Finestra titolo="Invite a friend" chiudi={() => setAperta(null)}>
          <Invitabili
            gruppo={gruppo}
            amici={amici}
            invita={(idAmico) => fai(invitaNelGruppo(gruppo.id, idAmico))}
          />
          <div className="campo">
            <span>Or share the group code</span>
            <Codice codice={gruppo.codice} invito={invitoGruppo(gruppo.codice)} />
            <small>People who use it wait here until an admin lets them in.</small>
          </div>
        </Finestra>
      )}
      {persona !== undefined && (
        <FinestraPersona
          gruppo={gruppo}
          persona={persona}
          conProfilo={persona.id === utente.id || amici.some((amico) => amico.id === persona.id)}
          fai={fai}
          chiudi={() => setAperta(null)}
        />
      )}
    </Scena>
  )
}

function Invitabili(props: { gruppo: DatiGruppo; amici: Amico[]; invita: (idAmico: string) => void }) {
  const fuori = []
  for (const amico of props.amici) {
    if (!props.gruppo.persone.some((persona) => persona.id === amico.id && persona.stato !== 'richiesta')) {
      fuori.push(amico)
    }
  }
  if (fuori.length === 0) {
    return <p>All your friends are already here or invited.</p>
  }
  return (
    <ul className="elenco">
      {fuori.map((amico) => (
        <li key={amico.id}>
          <Ritratto soggetto={{ avatar: amico.avatar }} nome={amico.soprannome} />
          <strong>{amico.soprannome}</strong>
          <button className="bottone piccolo" onClick={() => props.invita(amico.id)}>
            Invite<span className="nascosto"> {amico.soprannome}</span>
          </button>
        </li>
      ))}
    </ul>
  )
}

// ---------- La scheda del gruppo ----------

interface ProprietaFinestra {
  gruppo: DatiGruppo
  cambiato: (gruppo: DatiGruppo) => void
  chiudi: () => void
}

function FinestraScheda({ gruppo, cambiato, chiudi }: ProprietaFinestra) {
  const vai = useNavigate()
  const comando = gruppo.mio_ruolo !== 'membro'
  const [nome, setNome] = useState(gruppo.nome)
  const [mascotte, setMascotte] = useState(gruppo.mascotte)
  const [giorni, setGiorni] = useState(String(gruppo.settimana.obiettivo_prossimo))
  const [conferma, setConferma] = useState<'esci' | 'elimina' | null>(null)
  const [salvato, setSalvato] = useState(false)
  const [salvati, setSalvati] = useState(0) // quante volte si è salvato il modulo: la foto va per conto suo
  const [invio, setInvio] = useState(false) // il modulo sta partendo: intanto non si cambia
  const [errore, setErrore] = useState('')
  const [foto, setFoto] = useState('') // l'ultima mandata: il ricorso rimanda la stessa
  const [controllo, setControllo] = useState(false) // il server la sta guardando
  const [fermata, setFermata] = useState('') // cosa dice il server se l'ha fermata

  const mancano = 3 - quantiMembri(gruppo)
  const settimana = gruppo.settimana

  /** Dice se è andata bene. */
  async function salva(modifiche: Parameters<typeof cambiaGruppo>[1]) {
    setErrore('')
    setSalvato(false)
    try {
      cambiato(await cambiaGruppo(gruppo.id, modifiche))
      setSalvato(true)
      return true
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
      return false
    }
  }

  async function mandaModulo(evento: SubmitEvent) {
    evento.preventDefault()
    if (invio) {
      return
    }
    setInvio(true)
    if (await salva({ nome: nome.trim(), mascotte, giorni_settimana: Number(giorni) })) {
      setSalvati(salvati + 1)
    }
    setInvio(false)
  }

  async function caricaFoto(evento: ChangeEvent<HTMLInputElement>) {
    const file = evento.target.files?.[0]
    if (file === undefined) {
      return
    }
    try {
      const immagine = await preparaImmagine(file, 256, 256)
      setFoto(immagine)
      setFermata('')
      mandaFoto(immagine, false)
    } catch {
      setErrore("We couldn't open this picture. Try a JPG or PNG.")
    }
  }

  async function mandaFoto(immagine: string, ricorso: boolean) {
    setControllo(true)
    setErrore('')
    setSalvato(false)
    try {
      cambiato(await cambiaGruppo(gruppo.id, { foto: immagine, ricorso }))
      setFermata('')
      setSalvato(true)
    } catch (guasto) {
      if (guasto instanceof ErroreServer && guasto.codice === 'foto_fermata') {
        setFermata(guasto.messaggio)
      } else {
        setFermata('')
        setErrore(messaggioDi(guasto))
      }
    }
    setControllo(false)
  }

  let scrittaFoto = 'Change photo'
  if (controllo) {
    scrittaFoto = 'Checking your photo…'
  } else if (gruppo.foto === '') {
    scrittaFoto = 'Add a photo'
  }

  async function lascia() {
    setErrore('')
    try {
      if (conferma === 'elimina') {
        await eliminaGruppo(gruppo.id)
      } else {
        await esciDalGruppo(gruppo.id)
      }
      vai('/groups', { replace: true })
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }

  return (
    <Finestra titolo={gruppo.nome} chiudi={chiudi} salvati={salvati}>
      <div className="insieme">
        <Ritratto
          soggetto={{ mascotte: gruppo.mascotte, livello: gruppo.umore_mascotte.livello }}
          nome={gruppo.nome}
        />
        <div>
          <Fiamma streak={gruppo.streak} settimana={settimana} alta={72} />
          {gruppo.attivo && (
            <>
              <p>
                {settimana.fatti} of {settimana.obiettivo} days this week
              </p>
              <p className="aiuto">
                {settimana.salva_streak} {settimana.salva_streak === 1 ? 'streak saver' : 'streak savers'}{' '}
                left this month
              </p>
            </>
          )}
          {!gruppo.attivo && (
            <p>
              {mancano === 1 ? 'One more person' : mancano + ' more people'} and your group streak can start.
            </p>
          )}
        </div>
      </div>
      <p className="aiuto">A day counts when at least half the group studies in the group room.</p>
      <StanzaMese
        titolo="Your group's room"
        stanza={gruppo.stanza_mese}
        come="A new thing shows up each day that counts."
      />

      <div className="campo">
        <span>Group code</span>
        <Codice codice={gruppo.codice} invito={invitoGruppo(gruppo.codice)} />
      </div>

      {comando && (
        <form className="corpo" onSubmit={mandaModulo}>
          <label className="campo">
            <span>Group name</span>
            <input
              required
              minLength={2}
              maxLength={30}
              autoComplete="off"
              readOnly={invio}
              value={nome}
              onChange={(evento) => setNome(evento.target.value)}
            />
          </label>
          <div className="corpo" inert={invio}>
            <SceltaMascotte scelta={mascotte} cambia={setMascotte} />
            <Scelta
              titolo="Days a week you study together"
              nome="giorni"
              voci={VOCI_GIORNI}
              scelto={giorni}
              cambia={setGiorni}
            />
          </div>
          {settimana.obiettivo_prossimo !== settimana.obiettivo && (
            <p className="aiuto">
              From Monday it's {settimana.obiettivo_prossimo}. This week it's still {settimana.obiettivo}.
            </p>
          )}
          <div className="campo">
            <span>Group photo</span>
            <div className="fila">
              <label className="bottone chiaro piccolo carica">
                {scrittaFoto}
                <input
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  disabled={controllo}
                  onChange={caricaFoto}
                />
              </label>
              {gruppo.foto !== '' && (
                <button type="button" className="link" onClick={() => salva({ foto: '' })}>
                  Remove photo
                </button>
              )}
            </div>
            {fermata !== '' && (
              <FotoFermata messaggio={fermata} ricorri={() => mandaFoto(foto, true)} invio={controllo} />
            )}
          </div>
          <button className="bottone">Save changes</button>
        </form>
      )}
      {errore !== '' && (
        <p className="errore" role="alert">
          {errore}
        </p>
      )}
      <p role="status">{salvato && 'Saved.'}</p>

      {conferma === null && (
        <div className="fila pericoli">
          <button className="link" onClick={() => setConferma('esci')}>
            Leave group
          </button>
          {gruppo.mio_ruolo === 'creatore' && (
            <button className="link" onClick={() => setConferma('elimina')}>
              Delete group
            </button>
          )}
        </div>
      )}
      {conferma !== null && (
        <div className="campo">
          <p>
            {conferma === 'esci' &&
              'Leave ' + gruppo.nome + '? You can come back only if an admin lets you in.'}
            {conferma === 'elimina' &&
              'Delete ' + gruppo.nome + ' for everyone? Its streak is lost for good.'}
          </p>
          <div className="fila">
            <button className="bottone rosso" onClick={lascia}>
              {conferma === 'esci' ? 'Leave group' : 'Delete group'}
            </button>
            <button className="bottone chiaro" onClick={() => setConferma(null)}>
              Cancel
            </button>
          </div>
        </div>
      )}
    </Finestra>
  )
}

// ---------- Una persona ----------

function FinestraPersona(props: {
  gruppo: DatiGruppo
  persona: PersonaGruppo
  conProfilo: boolean // il profilo lo vedono solo gli amici
  fai: (azione: Promise<DatiGruppo>) => void
  chiudi: () => void
}) {
  const { gruppo, persona, fai } = props
  const { utente } = useUtente()
  const comando = gruppo.mio_ruolo !== 'membro'
  const altri = persona.id !== utente.id && persona.ruolo !== 'creatore'
  const amministratore = persona.ruolo === 'amministratore'
  return (
    <Finestra titolo={persona.soprannome} chiudi={props.chiudi}>
      <div className="insieme">
        <Ritratto soggetto={{ avatar: persona.avatar }} nome={persona.soprannome} />
        <div>
          <p>{persona.stato === 'invitato' ? "Hasn't answered the invite yet" : RUOLI[persona.ruolo]}</p>
          {props.conProfilo && (
            <Link className="bottone chiaro piccolo" to={'/profile/' + persona.id}>
              See profile
            </Link>
          )}
        </div>
      </div>
      {altri && gruppo.mio_ruolo === 'creatore' && persona.stato === 'membro' && (
        <div className="campo">
          <button
            className="bottone"
            onClick={() => fai(nominaAmministratore(gruppo.id, persona.id, !amministratore))}
          >
            {amministratore ? 'Take back admin role' : 'Make admin'}
          </button>
          <small>Admins can invite and remove people, change the place and edit the group.</small>
        </div>
      )}
      {altri && comando && (
        <button
          className="bottone rosso"
          onClick={() => {
            fai(togliDalGruppo(gruppo.id, persona.id))
            props.chiudi()
          }}
        >
          {persona.stato === 'invitato' ? 'Cancel invite' : 'Remove from group'}
        </button>
      )}
    </Finestra>
  )
}

// ---------- Il luogo ----------

function FinestraLuogo({ gruppo, cambiato, chiudi }: ProprietaFinestra) {
  const { utente, cambia } = useUtente()
  const [scelto, setScelto] = useState(gruppo.luogo)
  const [errore, setErrore] = useState('')
  const prezzo = gruppo.prezzo_luogo
  const gratis = prezzo === 0
  const poche = utente.monete < prezzo

  async function manda(evento: SubmitEvent) {
    evento.preventDefault()
    setErrore('')
    try {
      const risposta = await cambiaLuogo(gruppo.id, scelto, prezzo)
      cambia({ ...utente, monete: risposta.monete })
      cambiato(risposta.gruppo)
      chiudi()
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }

  return (
    <Finestra titolo={gratis ? 'Pick your place' : 'Move to a new place'} chiudi={chiudi}>
      <form className="corpo" onSubmit={manda}>
        <fieldset className="scelta luoghi">
          <legend className="nascosto">Place</legend>
          <div>
            {luoghi.map((luogo) => (
              <label key={luogo.id}>
                <input
                  type="radio"
                  name="luogo"
                  value={luogo.id}
                  checked={scelto === luogo.id}
                  onChange={() => setScelto(luogo.id)}
                />
                <img src={'/luoghi/piccole/' + luogo.id + '.webp'} alt="" loading="lazy" />
                {luogo.nome}
              </label>
            ))}
          </div>
        </fieldset>
        {gratis && <p>The first place is free. After that you can move once a month, for 500 coins.</p>}
        {!gratis && !gruppo.luogo_gia_cambiato && (
          <p>
            Moving costs {prezzo} coins, paid by you. You have {utente.monete}.
          </p>
        )}
        {gruppo.luogo_gia_cambiato && (
          <p>Your group already moved this month. You can move again next month.</p>
        )}
        {!gratis && !gruppo.luogo_gia_cambiato && poche && (
          <p className="aiuto">You earn coins every time you study.</p>
        )}
        {errore !== '' && (
          <p className="errore" role="alert">
            {errore}
          </p>
        )}
        <button
          className="bottone"
          disabled={scelto === '' || scelto === gruppo.luogo || gruppo.luogo_gia_cambiato || poche}
        >
          {gratis ? 'Move in' : 'Move for ' + prezzo + ' coins'}
        </button>
      </form>
    </Finestra>
  )
}

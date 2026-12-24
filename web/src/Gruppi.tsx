// I miei gruppi: sul ripiano ci sono le loro mascotte. Da qui se ne crea uno o si chiede di entrare con il codice.
import { useCallback, useEffect, useState } from 'react'
import type { SubmitEvent } from 'react'
import { useNavigate } from 'react-router'
import {
  accettaInvitoGruppo,
  chiediGruppo,
  creaGruppo,
  esciDalGruppo,
  leggiAmici,
  leggiFotoGruppo,
  leggiGruppi,
} from './api.ts'
import type { Amico, Gruppo } from './api.ts'
import { Fiamma, Finestra, Icona, Scelta, Scena } from './Pezzi.tsx'
import { Ritratto } from './Ritratto.tsx'
import mascotte from './mascotte_gruppi.json'
import { messaggioDi, quantiMembri, VOCI_GIORNI } from './testi.ts'
import './Gruppi.css'

const POSTI = 6
const MINIMO_PER_LA_STREAK = 3

export default function Gruppi() {
  const [gruppi, setGruppi] = useState<Gruppo[] | null>(null)
  const [finestra, setFinestra] = useState<'nuovo' | 'codice' | null>(null)
  const [errore, setErrore] = useState('')

  const carica = useCallback(async () => {
    try {
      setGruppi(await leggiGruppi())
      setErrore('')
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }, [])

  useEffect(() => {
    const primo = setTimeout(carica, 0)
    const giro = setInterval(carica, 60_000)
    return () => {
      clearTimeout(primo)
      clearInterval(giro)
    }
  }, [carica])

  async function fai(azione: () => Promise<unknown>) {
    try {
      await azione()
      await carica()
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }

  return (
    <Scena luogo="gaming" titolo="Groups" posti={(gruppi ?? []).length + 2}>
      {errore !== '' && (
        <p className="errore avviso" role="alert">
          {errore}
        </p>
      )}
      <ul className="mensola">
        {(gruppi ?? []).map((gruppo) => (
          <PostoGruppo key={gruppo.id} gruppo={gruppo} fai={fai} />
        ))}
        {gruppi !== null && (
          <>
            <li className="posto">
              <div className="figura">
                <span className="posto-libero">
                  <Icona disegno="M12 4v16M4 12h16" />
                </span>
              </div>
              <div className="etichetta">
                <button className="apri nome" onClick={() => setFinestra('nuovo')}>
                  Start a group
                </button>
                {gruppi.length === 0 && <span className="stato">3 to 6 friends</span>}
              </div>
            </li>
            <li className="posto">
              <div className="figura">
                <span className="posto-libero">
                  <Icona disegno="M8 20a4.5 4.5 0 1 0 0-9 4.5 4.5 0 0 0 0 9M11.5 12.5L20 4M16 8l3 3" />
                </span>
              </div>
              <div className="etichetta">
                <button className="apri nome" onClick={() => setFinestra('codice')}>
                  Join with a code
                </button>
              </div>
            </li>
          </>
        )}
      </ul>
      {finestra === 'nuovo' && <FinestraNuovo chiudi={() => setFinestra(null)} />}
      {finestra === 'codice' && <FinestraCodice chiudi={() => setFinestra(null)} fatto={carica} />}
    </Scena>
  )
}

function PostoGruppo({ gruppo, fai }: { gruppo: Gruppo; fai: (azione: () => Promise<unknown>) => void }) {
  const vai = useNavigate()
  const membri = quantiMembri(gruppo)
  const invitato = gruppo.mio_stato === 'invitato'
  const aspetta = gruppo.mio_stato === 'richiesta'
  let stato = membri + ' members'
  if (membri < MINIMO_PER_LA_STREAK) {
    stato = 'Needs ' + (MINIMO_PER_LA_STREAK - membri) + ' more'
  }

  return (
    <li className={aspetta ? 'posto offline' : 'posto'}>
      <div className="figura">
        {invitato && <span className="bandierina">You're invited</span>}
        <Ritratto
          soggetto={{ mascotte: gruppo.mascotte, livello: gruppo.umore_mascotte.livello }}
          nome={gruppo.nome}
        />
        {gruppo.foto !== '' && <FotoGruppo gruppo={gruppo} />}
        {gruppo.mio_stato === 'membro' && (
          <Fiamma streak={gruppo.streak} settimana={gruppo.settimana} />
        )}
      </div>
      <div className="etichetta">
        {gruppo.mio_stato === 'membro' && (
          <>
            <button className="apri nome" onClick={() => vai('/groups/' + gruppo.id)}>
              {gruppo.nome}
            </button>
            <span className="stato">{stato}</span>
          </>
        )}
        {invitato && (
          <>
            <strong className="nome">{gruppo.nome}</strong>
            <div className="fila">
              <button
                className="bottone sole piccolo"
                onClick={() => fai(() => accettaInvitoGruppo(gruppo.id))}
              >
                Join
              </button>
              <button className="bottone chiaro piccolo" onClick={() => fai(() => esciDalGruppo(gruppo.id))}>
                Decline
              </button>
            </div>
          </>
        )}
        {aspetta && (
          <>
            <strong className="nome">{gruppo.nome}</strong>
            <span className="stato">Waiting for an admin</span>
            <button className="link" onClick={() => fai(() => esciDalGruppo(gruppo.id))}>
              Cancel request
            </button>
          </>
        )}
      </div>
    </li>
  )
}

/** La foto del gruppo è una piccola polaroid appoggiata accanto alla mascotte. */
export function FotoGruppo({ gruppo }: { gruppo: Gruppo }) {
  const [immagine, setImmagine] = useState('')
  useEffect(() => {
    // gruppo.foto cambia a ogni foto nuova: solo allora si scarica di nuovo
    leggiFotoGruppo(gruppo.id)
      .then((risposta) => setImmagine(risposta.immagine))
      .catch(() => {}) // senza foto resta la mascotte
  }, [gruppo.id, gruppo.foto])
  if (immagine === '') {
    return null
  }
  return <img className="polaroid" src={immagine} alt="" />
}

// ---------- Scegliere la mascotte ----------

// Questi tre modelli non sono ancora nel sito: quando arrivano in public/modelli si toglie la lista
const SENZA_MODELLO = ['panda_rosso', 'polpo', 'fantasmino']

export function SceltaMascotte({ scelta, cambia }: { scelta: string; cambia: (id: string) => void }) {
  const pronte = mascotte.filter((voce) => !SENZA_MODELLO.includes(voce.id))
  return (
    <fieldset className="scelta mascotte">
      <legend>Mascot</legend>
      <div>
        {pronte.map((voce) => (
          <label key={voce.id}>
            <input
              type="radio"
              name="mascotte"
              value={voce.id}
              checked={scelta === voce.id}
              onChange={() => cambia(voce.id)}
            />
            <Ritratto soggetto={{ mascotte: voce.id, livello: 1 }} nome={voce.nome} />
            {voce.nome}
          </label>
        ))}
      </div>
    </fieldset>
  )
}

// ---------- Le due finestre ----------

function FinestraNuovo({ chiudi }: { chiudi: () => void }) {
  const vai = useNavigate()
  const [nome, setNome] = useState('')
  const [scelta, setScelta] = useState(mascotte[0].id)
  const [giorni, setGiorni] = useState('3')
  const [amici, setAmici] = useState<Amico[]>([])
  const [invitati, setInvitati] = useState<string[]>([])
  const [invio, setInvio] = useState(false)
  const [errore, setErrore] = useState('')

  useEffect(() => {
    leggiAmici()
      .then(setAmici)
      .catch(() => {}) // si può creare anche senza invitare nessuno
  }, [])

  function spunta(id: string) {
    if (invitati.includes(id)) {
      setInvitati(invitati.filter((altro) => altro !== id))
    } else {
      setInvitati([...invitati, id])
    }
  }

  async function manda(evento: SubmitEvent) {
    evento.preventDefault()
    setInvio(true)
    setErrore('')
    try {
      const gruppo = await creaGruppo({
        nome: nome.trim(),
        mascotte: scelta,
        giorni_settimana: Number(giorni),
        invitati,
      })
      vai('/groups/' + gruppo.id)
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
      setInvio(false)
    }
  }

  return (
    <Finestra titolo="Start a group" chiudi={chiudi}>
      <form className="corpo" onSubmit={manda}>
        <label className="campo">
          <span>Group name</span>
          <input
            required
            minLength={2}
            maxLength={30}
            autoComplete="off"
            value={nome}
            onChange={(evento) => setNome(evento.target.value)}
          />
        </label>
        <SceltaMascotte scelta={scelta} cambia={setScelta} />
        <Scelta
          titolo="Days a week you study together"
          nome="giorni"
          voci={VOCI_GIORNI}
          scelto={giorni}
          cambia={setGiorni}
        />
        {amici.length > 0 && (
          <fieldset className="scelta invitati">
            <legend>Invite friends (up to {POSTI - 1})</legend>
            <div>
              {amici.map((amico) => (
                <label key={amico.id}>
                  <input
                    type="checkbox"
                    checked={invitati.includes(amico.id)}
                    disabled={!invitati.includes(amico.id) && invitati.length === POSTI - 1}
                    onChange={() => spunta(amico.id)}
                  />
                  {amico.soprannome}
                </label>
              ))}
            </div>
          </fieldset>
        )}
        <p className="aiuto">A group streak starts when {MINIMO_PER_LA_STREAK} people have joined.</p>
        {errore !== '' && (
          <p className="errore" role="alert">
            {errore}
          </p>
        )}
        <button className="bottone" disabled={invio}>
          Start group
        </button>
      </form>
    </Finestra>
  )
}

function FinestraCodice({ chiudi, fatto }: { chiudi: () => void; fatto: () => void }) {
  const [codice, setCodice] = useState('')
  const [risposta, setRisposta] = useState('')
  const [errore, setErrore] = useState('')

  async function manda(evento: SubmitEvent) {
    evento.preventDefault()
    setErrore('')
    setRisposta('')
    try {
      const gruppo = await chiediGruppo(codice)
      if (gruppo.mio_stato === 'membro') {
        setRisposta("You're in " + gruppo.nome + '.')
      } else {
        setRisposta('Request sent. An admin of ' + gruppo.nome + ' has to let you in.')
      }
      setCodice('')
      fatto()
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }

  return (
    <Finestra titolo="Join with a code" chiudi={chiudi}>
      <form className="campo" onSubmit={manda}>
        <label htmlFor="codice-gruppo">Group code</label>
        <div className="riga-codice">
          <input
            id="codice-gruppo"
            required
            maxLength={20}
            autoComplete="off"
            autoCapitalize="characters"
            aria-describedby="aiuto-codice"
            value={codice}
            onChange={(evento) => setCodice(evento.target.value)}
          />
          <button className="bottone">Ask to join</button>
        </div>
        <small id="aiuto-codice">Anyone in the group can give you the code.</small>
      </form>
      {errore !== '' && (
        <p className="errore" role="alert">
          {errore}
        </p>
      )}
      <p role="status">{risposta}</p>
    </Finestra>
  )
}

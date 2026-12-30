// Gli amici: ognuno è un pupazzetto sul ripiano, con sotto cosa sta facendo e accanto la fiamma della streak a due.
import { useCallback, useEffect, useState } from 'react'
import type { SubmitEvent } from 'react'
import { Link } from 'react-router'
import {
  accettaAmico,
  bloccaAmico,
  chiediAmicizia,
  leggiAmici,
  leggiRichiesteAmicizia,
  proponiObiettivo,
  togliAmico,
  togliProposta,
} from './api.ts'
import type { Amico, PersonaVicina, Presenza } from './api.ts'
import { Codice, Fiamma, Finestra, Icona, Scelta, Scena } from './Pezzi.tsx'
import { Ritratto } from './Ritratto.tsx'
import { RitrattoVivo } from './RitrattoVivo.tsx'
import { StanzaMese } from './StanzaMese.tsx'
import { segnaRichieste } from './richieste.ts'
import { indirizzoAula } from './aule.ts'
import { useUtente } from './contesto.ts'
import { NOMI_MODALITA } from './modalita.ts'
import { useStrada } from './strada.ts'
import { codiceDa, giorniScritti, invitoAmico, messaggioDi, VOCI_GIORNI } from './testi.ts'

const OGNI_MINUTO = 60_000

const ORDINE = { studying: 0, online: 1, offline: 2 }

// cappelli a punta: la nuvoletta sale, se no ne copre la cima
const A_PUNTA = ['cappello_da_mago', 'cappello_festa']

function classiDi(amico: Amico): string {
  const classi = 'posto seduto ' + amico.presenza.stato
  if (amico.avatar.testa !== undefined && A_PUNTA.includes(amico.avatar.testa)) {
    return classi + ' a-punta'
  }
  return classi
}

function statoScritto(presenza: Presenza): string {
  if (presenza.stato === 'offline') {
    return 'Offline'
  }
  if (presenza.stato === 'online') {
    return 'Online'
  }
  if (presenza.corso) {
    return 'Studying ' + presenza.corso
  }
  if (presenza.modalita !== undefined) {
    return 'Studying, ' + NOMI_MODALITA[presenza.modalita]
  }
  return 'Studying'
}

export default function Amici() {
  const { entra } = useStrada()
  const [amici, setAmici] = useState<Amico[] | null>(null)
  const [ricevute, setRicevute] = useState<PersonaVicina[]>([])
  const [inviate, setInviate] = useState<PersonaVicina[]>([])
  const [aperto, setAperto] = useState<string | null>(null) // id dell'amico nella finestra
  const [aggiunge, setAggiunge] = useState(false)
  const [errore, setErrore] = useState('')

  const carica = useCallback(async () => {
    try {
      const [elenco, richieste] = await Promise.all([leggiAmici(), leggiRichiesteAmicizia()])
      elenco.sort((uno, altro) => ORDINE[uno.presenza.stato] - ORDINE[altro.presenza.stato])
      setAmici(elenco)
      setRicevute(richieste.ricevute)
      segnaRichieste(richieste.ricevute.length)
      setInviate(richieste.inviate)
      setErrore('')
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }, [])

  useEffect(() => {
    // il primo giro parte subito, poi uno al minuto: serve anche a restare "online" per gli altri
    const primo = setTimeout(carica, 0)
    const giro = setInterval(carica, OGNI_MINUTO)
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

  /** L'amico cambiato arriva già nella risposta: si mette al posto del vecchio. */
  function aggiorna(nuovo: Amico) {
    const elenco = []
    for (const amico of amici ?? []) {
      elenco.push(amico.id === nuovo.id ? nuovo : amico)
    }
    setAmici(elenco)
  }

  const scelto = amici?.find((amico) => amico.id === aperto)

  // tutti quelli sul ripiano, più il posto per aggiungerne uno
  const posti = ricevute.length + (amici ?? []).length + inviate.length + 1

  return (
    <Scena luogo="friends" titolo="Friends" posti={posti}>
      {errore !== '' && (
        <p className="errore avviso" role="alert">
          {errore}
        </p>
      )}
      {amici === null && errore === '' && <p className="nascosto">Loading your friends</p>}
      <ul className="mensola">
        {ricevute.map((persona) => (
          <li className="posto" key={persona.id}>
            <div className="figura">
              <span className="bandierina">Wants to be friends</span>
              <RitrattoVivo avatar={persona.avatar} nome={persona.soprannome} />
            </div>
            <div className="etichetta">
              <strong className="nome">{persona.soprannome}</strong>
              <div className="fila">
                <button className="bottone sole piccolo" onClick={() => fai(() => accettaAmico(persona.id))}>
                  Accept
                </button>
                <button className="bottone chiaro piccolo" onClick={() => fai(() => togliAmico(persona.id))}>
                  Decline
                </button>
              </div>
            </div>
          </li>
        ))}

        {(amici ?? []).map((amico) => (
          <li className={classiDi(amico)} key={amico.id}>
            <div className="figura">
              {amico.compleanno_oggi && <span className="bandierina">It's my birthday!</span>}
              {!amico.compleanno_oggi && amico.proposta !== null && !amico.proposta.mia && (
                <span className="bandierina">Set your days</span>
              )}
              <RitrattoVivo
                avatar={amico.avatar}
                nome={amico.soprannome}
                seduto
                dorme={amico.presenza.stato === 'offline'}
                attesa={amico.presenza.stato === 'studying' ? 'scrivere' : undefined}
              />
              <Fiamma streak={amico.streak_insieme} settimana={amico.settimana_insieme} />
            </div>
            <div className="etichetta">
              <button className="apri nome" onClick={() => setAperto(amico.id)}>
                {amico.soprannome}
              </button>
              <span className="stato">{statoScritto(amico.presenza)}</span>
              {amico.presenza.codice_stanza && (
                <button
                  className="bottone sole piccolo"
                  onClick={() => entra(amico.presenza.codice_stanza!, { inVoce: true })}
                >
                  Join<span className="nascosto"> {amico.soprannome}</span>
                </button>
              )}
            </div>
          </li>
        ))}

        {inviate.map((persona) => (
          <li className="posto offline" key={persona.id}>
            <div className="figura">
              <Ritratto soggetto={{ avatar: persona.avatar }} nome={persona.soprannome} />
            </div>
            <div className="etichetta">
              <strong className="nome">{persona.soprannome}</strong>
              <span className="stato">Hasn't answered yet</span>
              <button className="link" onClick={() => fai(() => togliAmico(persona.id))}>
                Cancel request
              </button>
            </div>
          </li>
        ))}

        {amici !== null && (
          <li className="posto">
            <div className="figura">
              <span className="posto-libero">
                <Icona disegno="M12 4v16M4 12h16" />
              </span>
            </div>
            <div className="etichetta">
              <button className="apri nome" onClick={() => setAggiunge(true)}>
                Add a friend
              </button>
              {amici.length === 0 && <span className="stato">Your shelf is waiting for them</span>}
            </div>
          </li>
        )}
      </ul>

      {scelto !== undefined && (
        <FinestraAmico
          amico={scelto}
          aggiorna={aggiorna}
          tolto={() => {
            setAperto(null)
            carica()
          }}
          chiudi={() => setAperto(null)}
        />
      )}
      {aggiunge && <FinestraAggiungi chiudi={() => setAggiunge(false)} fatto={carica} />}
    </Scena>
  )
}

// ---------- Aggiungere un amico ----------

function FinestraAggiungi({ chiudi, fatto }: { chiudi: () => void; fatto: () => void }) {
  const { utente } = useUtente()
  const [codice, setCodice] = useState('')
  const [mandate, setMandate] = useState(0) // quante richieste
  const [risposta, setRisposta] = useState('')
  const [errore, setErrore] = useState('')

  async function manda(evento: SubmitEvent) {
    evento.preventDefault()
    setErrore('')
    setRisposta('')
    try {
      const { stato } = await chiediAmicizia(codice)
      if (stato === 'amici') {
        setRisposta('You two are friends now.')
      } else {
        setRisposta('Request sent. Your friend has to accept it.')
      }
      setCodice('')
      setMandate(mandate + 1)
      fatto()
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }

  return (
    <Finestra titolo="Add a friend" chiudi={chiudi} salvati={mandate}>
      <div className="campo">
        <span>Your code, to share with friends</span>
        <Codice codice={utente.codice_amico} invito={invitoAmico(utente.codice_amico)} />
      </div>
      <form className="campo" onSubmit={manda}>
        <label htmlFor="codice-amico">Got a friend's code?</label>
        <div className="riga-codice">
          <input
            id="codice-amico"
            required
            maxLength={200}
            autoComplete="off"
            autoCapitalize="characters"
            value={codice}
            onChange={(evento) => setCodice(codiceDa(evento.target.value))}
          />
          <button className="bottone">Send request</button>
        </div>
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

// ---------- Un amico da vicino ----------

type Pericolo = 'togli' | 'blocca'

function FinestraAmico(props: {
  amico: Amico
  aggiorna: (amico: Amico) => void
  tolto: () => void
  chiudi: () => void
}) {
  const { amico } = props
  const { utente } = useUtente()
  const { entra, apri } = useStrada()
  const [chiamo, setChiamo] = useState(false)
  const [giorni, setGiorni] = useState(String(amico.settimana_insieme.obiettivo_prossimo))
  const [pericolo, setPericolo] = useState<Pericolo | null>(null)
  const [errore, setErrore] = useState('')

  async function chiama() {
    setChiamo(true)
    setErrore('')
    try {
      const nome = utente.soprannome + ' and ' + amico.soprannome
      await apri({ id_aula: amico.id_aula, nome, modalita: 'libera' }, [amico.id])
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
      setChiamo(false)
    }
  }

  async function obiettivo(azione: Promise<Amico>) {
    setErrore('')
    try {
      props.aggiorna(await azione)
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }

  async function conferma(evento: SubmitEvent) {
    evento.preventDefault()
    setErrore('')
    try {
      if (pericolo === 'togli') {
        await togliAmico(amico.id)
      } else {
        await bloccaAmico(amico.id)
      }
      props.tolto()
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }

  const stanza = amico.presenza.codice_stanza
  const settimana = amico.settimana_insieme
  const proposta = amico.proposta

  return (
    <Finestra titolo={amico.soprannome} chiudi={props.chiudi}>
      <div className="insieme">
        <Ritratto soggetto={{ avatar: amico.avatar }} nome={amico.soprannome} />
        <div>
          <Fiamma streak={amico.streak_insieme} settimana={settimana} alta={72} />
          <p>
            {settimana.fatti} of {settimana.obiettivo} days together this week
          </p>
          <p className="aiuto">
            {settimana.salva_streak} {settimana.salva_streak === 1 ? 'skip' : 'skips'} left this month
          </p>
          <Link className="link" to={'/profile/' + amico.id}>
            See profile
          </Link>
        </div>
      </div>

      <div className="campo">
        <div className="fila">
          {stanza && (
            <button className="bottone sole" onClick={() => entra(stanza, { inVoce: true })}>
              Join their room
            </button>
          )}
          <button className={stanza ? 'bottone chiaro' : 'bottone sole'} disabled={chiamo} onClick={chiama}>
            Call {amico.soprannome}
          </button>
          <Link className="link" to={indirizzoAula(amico.id_aula)}>
            Go to your room
          </Link>
        </div>
        {amico.presenza.stato === 'offline' && (
          <small>{amico.soprannome} is offline: the call rings only while Besidely is open.</small>
        )}
      </div>

      {proposta !== null && !proposta.mia && (
        <div className="proposta">
          <p>
            {amico.soprannome} wants to study together {giorniScritti(proposta.giorni_settimana)}.
          </p>
          <div className="fila">
            <button
              className="bottone piccolo"
              onClick={() => obiettivo(proponiObiettivo(amico.id, proposta.giorni_settimana))}
            >
              Agree
            </button>
            <button className="bottone chiaro piccolo" onClick={() => obiettivo(togliProposta(amico.id))}>
              No thanks
            </button>
          </div>
        </div>
      )}
      {proposta !== null && proposta.mia && (
        <div className="proposta">
          <p>
            You suggested {giorniScritti(proposta.giorni_settimana)}. Waiting for {amico.soprannome}.
          </p>
          <button className="bottone chiaro piccolo" onClick={() => obiettivo(togliProposta(amico.id))}>
            Take it back
          </button>
        </div>
      )}
      {proposta === null && (
        <div className="campo">
          <Scelta
            titolo="Days a week you study together"
            nome="giorni-insieme"
            voci={VOCI_GIORNI}
            scelto={giorni}
            cambia={setGiorni}
          />
          {Number(giorni) !== settimana.obiettivo_prossimo && (
            <button className="bottone" onClick={() => obiettivo(proponiObiettivo(amico.id, Number(giorni)))}>
              Suggest {giorniScritti(Number(giorni))}
            </button>
          )}
          <small>It changes when {amico.soprannome} agrees.</small>
        </div>
      )}
      <StanzaMese
        titolo="Your room together"
        stanza={amico.stanza_mese}
        come="A new thing shows up each day you study together."
      />

      {errore !== '' && (
        <p className="errore" role="alert">
          {errore}
        </p>
      )}

      {pericolo === null && (
        <div className="fila pericoli">
          <button className="link" onClick={() => setPericolo('togli')}>
            Remove friend
          </button>
          <button className="link" onClick={() => setPericolo('blocca')}>
            Block
          </button>
        </div>
      )}
      {pericolo !== null && (
        <form className="campo" onSubmit={conferma}>
          {pericolo === 'togli' && <p>Remove {amico.soprannome}? Your streak together ends too.</p>}
          {pericolo === 'blocca' && (
            <p>
              Block {amico.soprannome}? You stop being friends and they can't send you new requests. We won't
              tell them.
            </p>
          )}
          <div className="fila">
            <button className="bottone rosso">{pericolo === 'togli' ? 'Remove friend' : 'Block'}</button>
            <button type="button" className="bottone chiaro" onClick={() => setPericolo(null)}>
              Cancel
            </button>
          </div>
        </form>
      )}
    </Finestra>
  )
}

// La strada per la stanza: aprirne una o entrare con un codice, la porta, la stanza, e uscendo quanto si è guadagnato.
import { useEffect, useState } from 'react'
import type { SubmitEvent } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router'
import type { EsitoSessione } from './api.ts'
import { Scena } from './Pezzi.tsx'
import Stanza, { Guadagno, Ingresso } from './Stanza.tsx'
import { useUtente } from './contesto.ts'
import { useStrada } from './strada.ts'
import type { Arrivo } from './strada.ts'
import { messaggioDi } from './testi.ts'

/** Senza un codice nell'indirizzo: si apre una stanza o se ne scrive uno. */
export function ApriStanza() {
  const { utente } = useUtente()
  const { apri } = useStrada()
  const vai = useNavigate()
  const [codice, setCodice] = useState('')
  const [errore, setErrore] = useState('')
  const [invio, setInvio] = useState(false)

  async function apriMia() {
    setInvio(true)
    try {
      await apri({ nome: utente.soprannome + "'s room", modalita: 'libera', luogo: 'lofi' }, [])
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
      setInvio(false)
    }
  }

  function entraConCodice(evento: SubmitEvent) {
    evento.preventDefault()
    vai('/room/' + encodeURIComponent(codice.trim()), { state: { da: '/explore' } })
  }

  return (
    <Scena luogo="lofi" titolo="Study room">
      <div className="cartellino porta-stanza">
        <h2>Open a room</h2>
        <p>Study alone or call your friends in. You pick the study mode inside.</p>
        <button className="bottone" disabled={invio} onClick={apriMia}>
          Open my room
        </button>
        <form className="campo" onSubmit={entraConCodice}>
          <label htmlFor="codice-stanza">Got a room code?</label>
          <div className="riga-codice">
            <input
              id="codice-stanza"
              required
              maxLength={20}
              autoComplete="off"
              autoCapitalize="characters"
              placeholder="OTTER-4821"
              value={codice}
              onChange={(evento) => setCodice(evento.target.value)}
            />
            <button className="bottone chiaro">Find room</button>
          </div>
        </form>
        {errore !== '' && (
          <p className="errore" role="alert">
            {errore}
          </p>
        )}
      </div>
    </Scena>
  )
}

/** Quando si cambia stanza App.tsx dà una chiave nuova: qui dentro il codice è sempre lo stesso. */
export default function PaginaStanza() {
  const { utente } = useUtente()
  const { codice } = useParams()
  const vai = useNavigate()
  const luogo = useLocation()
  const [arrivo] = useState<Arrivo>(luogo.state ?? {})
  const [dentro, setDentro] = useState(arrivo.dentro === true)
  const [esito, setEsito] = useState<EsitoSessione | null>(null)
  const casa = arrivo.da ?? '/friends'

  useEffect(() => {
    document.title = 'Study room · Besidely'
  }, [])

  // chi ricarica la pagina rientra nella stanza, ma non fa squillare di nuovo gli amici
  useEffect(() => {
    if (dentro) {
      vai(luogo.pathname, { replace: true, state: { dentro: true, da: arrivo.da } })
    }
  }, [dentro, vai, luogo.pathname, arrivo.da])

  if (esito !== null) {
    return (
      <Scena luogo="salotto" titolo="Session over">
        <div className="cartellino porta-stanza">
          <Guadagno esito={esito} />
          <button className="bottone" autoFocus onClick={() => vai(casa, { replace: true })}>
            Done
          </button>
        </div>
      </Scena>
    )
  }
  if (!dentro) {
    return (
      <Ingresso
        codice={codice!}
        suEntra={() => setDentro(true)}
        suAnnulla={() => vai(casa, { replace: true })}
      />
    )
  }
  return (
    <Stanza
      codice={codice!}
      io={utente.id}
      subitoInVoce={arrivo.inVoce}
      chiama={arrivo.chiama}
      suUscita={(guadagnato) => {
        if (guadagnato === null) {
          vai(casa, { replace: true })
        } else {
          setEsito(guadagnato)
        }
      }}
    />
  )
}

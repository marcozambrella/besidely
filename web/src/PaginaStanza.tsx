// La stanza dal vivo: la porta per chi arriva con un codice, la stanza, e uscendo quanto si è guadagnato.
import { useEffect, useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router'
import type { EsitoSessione } from './api.ts'
import { Scena } from './Pezzi.tsx'
import Stanza, { Guadagno, Ingresso } from './Stanza.tsx'
import { useUtente } from './contesto.ts'
import type { Arrivo } from './strada.ts'

/** Quando si cambia stanza App.tsx dà una chiave nuova: qui dentro il codice è sempre lo stesso. */
export default function PaginaStanza() {
  const { utente } = useUtente()
  const { codice } = useParams()
  const vai = useNavigate()
  const luogo = useLocation()
  const [arrivo] = useState<Arrivo>(luogo.state ?? {})
  const [dentro, setDentro] = useState(arrivo.dentro === true)
  const [esito, setEsito] = useState<EsitoSessione | null>(null)
  const casa = arrivo.da ?? '/rooms'

  useEffect(() => {
    document.title = 'Study room · Besidely'
  }, [])

  // chi ricarica la pagina rientra nella stanza, ma non fa squillare di nuovo gli amici
  useEffect(() => {
    if (dentro) {
      vai(luogo.pathname, { replace: true, state: { dentro: true, da: arrivo.da, idCorso: arrivo.idCorso } })
    }
  }, [dentro, vai, luogo.pathname, arrivo.da, arrivo.idCorso])

  if (esito !== null) {
    return (
      <Scena luogo="aula" titolo="Session over">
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
      idCorso={arrivo.idCorso}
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

// La stanza dal vivo: la porta per chi arriva con un codice, la stanza, e uscendo quello che si è avuto.
import { useEffect, useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router'
import { FineSessione } from './FineSessione.tsx'
import Stanza, { Ingresso } from './Stanza.tsx'
import type { Uscita } from './Stanza.tsx'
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
  const [uscita, setUscita] = useState<Uscita | null>(null)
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

  if (uscita !== null) {
    return <FineSessione uscita={uscita} chiudi={() => vai(casa, { replace: true })} />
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
      suUscita={(fatta) => {
        if (fatta === null) {
          vai(casa, { replace: true })
        } else {
          setUscita(fatta)
        }
      }}
    />
  )
}

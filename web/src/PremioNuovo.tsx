// Un premio della streak appena arrivato, con il tasto per metterlo subito a Sid. Sta nel fumetto della home e a fine
// sessione: finché la persona non risponde, il server lo ricorda.
import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { cambiaUtente } from './api.ts'
import { effetto } from './chiamate.ts'
import { useUtente } from './contesto.ts'
import { metteSid, segnaVisti } from './sid.ts'
import type { Premio } from './sid.ts'
import { messaggioDi } from './testi.ts'

interface Proprieta {
  premi: Premio[] // almeno uno
  messo: () => void // ce l'ha addosso: si festeggia
  chiudi: () => void
}

export function PremioNuovo({ premi, messo, chiudi }: Proprieta) {
  const { utente, cambia } = useUtente()
  const [invio, setInvio] = useState(false)
  const [errore, setErrore] = useState('')
  const premio = premi[premi.length - 1] // chi ha già una streak lunga ne riceve tanti insieme: qui sta l'ultimo

  useEffect(() => effetto('premio'), [])

  async function metti() {
    setInvio(true)
    try {
      cambia(await cambiaUtente({ sid: metteSid(utente.sid, premio, true) }))
      segnaVisti()
      effetto('trovato')
      messo()
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
      setInvio(false)
    }
  }

  function basta() {
    segnaVisti()
    chiudi()
  }

  return (
    <div className="premio-nuovo">
      <p>
        {premio.giorni}-day streak! You unlocked <strong>{premio.nome}</strong> for Sid
        {premi.length > 1 && (
          <>
            , and <Link to="/sid">{premi.length - 1} more</Link>
          </>
        )}
        .
      </p>
      {errore !== '' && (
        <p className="errore" role="alert">
          {errore}
        </p>
      )}
      <div className="fila">
        <button className="bottone sole" disabled={invio} onClick={metti}>
          Put it on
        </button>
        <button className="link" onClick={basta}>
          Not now
        </button>
      </div>
    </div>
  )
}

// Il negozio: da una parte la propria persona che si prova le cose, dall'altra gli scaffali divisi per rarità.
// Si paga solo con le monete guadagnate studiando.
import { lazy, Suspense, useEffect, useState } from 'react'
import { cambiaUtente, compraOggetto, ErroreServer, leggiNegozio } from './api.ts'
import type { Negozio as Dati, Oggetto, Rarita, Utente } from './api.ts'
import type { Gesto } from './Avatar3D.tsx'
import { CartellinoRarita, Icona, Monete, Scena } from './Pezzi.tsx'
import { indossa } from './aspetto.ts'
import { useUtente } from './contesto.ts'
import { messaggioDi, RARITA } from './testi.ts'
import './Poster.css'
import './Negozio.css'

const Camerino = lazy(async () => {
  const scene = await import('./Scene3D.tsx')
  return { default: scene.Camerino }
})

export default function Negozio() {
  const { utente, cambia } = useUtente()
  const [negozio, setNegozio] = useState<Dati | null>(null)
  const [scelto, setScelto] = useState<Oggetto | null>(null)
  const [girato, setGirato] = useState(false)
  const [gesto, setGesto] = useState<Gesto | null>(null)
  const [errore, setErrore] = useState('')
  const [invio, setInvio] = useState(false)

  useEffect(() => {
    leggiNegozio()
      .then(setNegozio)
      .catch((guasto) => setErrore(messaggioDi(guasto)))
  }, [])

  function prova(oggetto: Oggetto | null) {
    setScelto(oggetto)
    setErrore('')
    setGirato(oggetto !== null && oggetto.posto === 'schiena') // uno zaino si guarda da dietro
  }

  async function compra(oggetto: Oggetto) {
    setInvio(true)
    setErrore('')
    try {
      const risposta = await compraOggetto(oggetto.id)
      setNegozio({ ...negozio!, posseduti: risposta.posseduti })
      cambia({ ...utente, monete: risposta.monete })
      setGesto('festeggia')
      setTimeout(() => setGesto(null), 1600)
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
      if (guasto instanceof ErroreServer && guasto.codice === 'gia_tuo') {
        setNegozio(await leggiNegozio()) // comprato poco fa da un altro schermo
      }
    }
    setInvio(false)
  }

  async function metti(oggetto: Oggetto, addosso: boolean) {
    setInvio(true)
    setErrore('')
    try {
      const id = addosso ? oggetto.id : undefined
      if (oggetto.posto === 'banner') {
        cambia(await cambiaUtente({ banner: id ?? '' }))
      } else {
        cambia(await cambiaUtente({ avatar: indossa(utente.avatar, oggetto.posto, id) }))
      }
      if (!addosso) {
        prova(null)
      }
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
    setInvio(false)
  }

  let avatar = utente.avatar
  let poster = utente.banner
  if (scelto?.posto === 'banner') {
    poster = scelto.id
  } else if (scelto) {
    avatar = indossa(avatar, scelto.posto, scelto.id)
  }

  return (
    <Scena luogo="spagna" titolo="Shop" classe="negozio">
      <div className="bottega">
        <main>
          {negozio === null && errore === '' && <p role="status">Opening the shop…</p>}
          {negozio !== null && <Scaffali negozio={negozio} utente={utente} scelto={scelto} prova={prova} />}
        </main>
        <aside className="camerino" aria-label="Fitting room">
          <div className="specchio">
            {/* un'immagine sua la vede solo nel profilo: qui il muro resta vuoto */}
            {poster !== '' && poster !== 'caricato' && <div className={'poster ' + poster} />}
            <Suspense fallback={null}>
              <Camerino avatar={avatar} gesto={gesto} girato={girato} />
            </Suspense>
            <p className="borsellino">
              <span className="nascosto">You have </span>
              <Monete quante={utente.monete} />
            </p>
            <button
              className="gira"
              aria-label="Turn around"
              aria-pressed={girato}
              onClick={() => setGirato(!girato)}
            >
              <Icona disegno="M20 11a8 8 0 1 0-2.3 6.2M20 4v7h-7" />
              <span>Turn around</span>
            </button>
          </div>
          <div className="cartellino cassa">
            {scelto === null && (
              <p>
                Pick anything to try it on.
                <span className="lungo"> You earn 1 coin for every minute you study.</span>
              </p>
            )}
            {scelto !== null && (
              <Cassa
                oggetto={scelto}
                utente={utente}
                mio={eMio(negozio!, scelto)}
                invio={invio}
                compra={() => compra(scelto)}
                metti={(addosso) => metti(scelto, addosso)}
                basta={() => prova(null)}
              />
            )}
            {errore !== '' && (
              <p className="errore" role="alert">
                {errore}
              </p>
            )}
          </div>
        </aside>
      </div>
    </Scena>
  )
}

function eMio(negozio: Dati, oggetto: Oggetto): boolean {
  return oggetto.gratis || negozio.posseduti.includes(oggetto.id)
}

function haAddosso(utente: Utente, oggetto: Oggetto): boolean {
  if (oggetto.posto === 'banner') {
    return utente.banner === oggetto.id
  }
  return utente.avatar[oggetto.posto] === oggetto.id
}

// ---------- Gli scaffali ----------

interface ProprietaScaffali {
  negozio: Dati
  utente: Utente
  scelto: Oggetto | null
  prova: (oggetto: Oggetto) => void
}

/** Tutti gli oggetti sono una scelta sola: dalla tastiera le frecce passano da uno all'altro, e Tab va alla cassa. */
function Scaffali(props: ProprietaScaffali) {
  const { oggetti } = props.negozio
  return (
    <div role="radiogroup" aria-label="Things to try on">
      {(Object.keys(RARITA) as Rarita[]).map((rarita) => (
        <section key={rarita} aria-label={RARITA[rarita].nome}>
          <h2>
            <CartellinoRarita rarita={rarita} />
          </h2>
          <Scaffale {...props} oggetti={oggetti.filter((uno) => uno.rarita === rarita && !uno.gratis)} />
        </section>
      ))}
      <section aria-label="Free for everyone">
        <h2>
          <span className="rarita gratis">Free for everyone</span>
        </h2>
        <Scaffale {...props} oggetti={oggetti.filter((uno) => uno.gratis)} />
      </section>
    </div>
  )
}

function Scaffale(props: ProprietaScaffali & { oggetti: Oggetto[] }) {
  return (
    <ul className="mensola">
      {props.oggetti.map((oggetto) => (
        <li key={oggetto.id}>
          <label className="posto">
            <input
              className="nascosto"
              type="radio"
              name="oggetto"
              checked={props.scelto?.id === oggetto.id}
              onChange={() => props.prova(oggetto)}
            />
            <span className="figura">
              <FotoOggetto oggetto={oggetto} />
            </span>
            <span className="etichetta">
              <span className="nome">{oggetto.nome}</span>
              <Cartellino
                oggetto={oggetto}
                mio={eMio(props.negozio, oggetto)}
                addosso={haAddosso(props.utente, oggetto)}
              />
            </span>
          </label>
        </li>
      ))}
    </ul>
  )
}

/** Le foto le fa modelli3d/crea_modelli.py; i poster sono disegnati in Poster.css. */
export function FotoOggetto({ oggetto }: { oggetto: Oggetto }) {
  if (oggetto.posto === 'banner') {
    return (
      <span className="quadro">
        <span className={'poster ' + oggetto.id} />
      </span>
    )
  }
  return <img src={'/negozio/' + oggetto.id + '.webp'} width="288" height="288" alt="" loading="lazy" />
}

function Cartellino({ oggetto, mio, addosso }: { oggetto: Oggetto; mio: boolean; addosso: boolean }) {
  if (addosso) {
    return <span className="prezzo mio">{oggetto.posto === 'banner' ? 'On your wall' : 'Wearing it'}</span>
  }
  if (mio) {
    return <span className="prezzo mio">Yours</span>
  }
  return (
    <span className="prezzo">
      <Monete quante={oggetto.prezzo} />
    </span>
  )
}

// ---------- La cassa ----------

function Cassa(props: {
  oggetto: Oggetto
  utente: Utente
  mio: boolean
  invio: boolean
  compra: () => void
  metti: (addosso: boolean) => void
  basta: () => void
}) {
  const { oggetto, utente, mio, invio } = props
  const addosso = haAddosso(utente, oggetto)
  const mancano = oggetto.prezzo - utente.monete
  const eUnPoster = oggetto.posto === 'banner'

  let frase = 'Trying it on.'
  if (addosso) {
    frase = eUnPoster ? 'On your wall.' : "You're wearing it."
  } else if (mio && utente.banner === 'caricato' && eUnPoster) {
    frase = 'Yours. It takes the place of your own picture.'
  } else if (mio) {
    frase = "It's yours."
  } else if (mancano > 0) {
    frase = mancano.toLocaleString('en-US') + ' coins to go.'
  }

  return (
    <>
      <div role="status">
        <h2>{oggetto.nome}</h2>
        <CartellinoRarita rarita={oggetto.rarita} />
        <p>{frase}</p>
      </div>
      <div className="azioni">
        {!mio && (
          <button className="bottone sole" disabled={invio || mancano > 0} onClick={props.compra}>
            Buy for <Monete quante={oggetto.prezzo} />
          </button>
        )}
        {mio && !addosso && (
          <button className="bottone" disabled={invio} onClick={() => props.metti(true)}>
            {eUnPoster ? 'Hang it up' : 'Wear it'}
          </button>
        )}
        {mio && addosso && (
          <button className="bottone chiaro" disabled={invio} onClick={() => props.metti(false)}>
            {eUnPoster ? 'Take it down' : 'Take it off'}
          </button>
        )}
        {!addosso && (
          <button className="link" onClick={props.basta}>
            Back to my look
          </button>
        )}
      </div>
    </>
  )
}

// La bottega all'angolo del palazzo: il banco con i pacchetti, un armadio pieno con le cose belle in alto, e la
// propria persona che si prova tutto. Si paga solo con le monete guadagnate studiando.
import { lazy, Suspense, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { cambiaUtente, compraOggetto, ErroreServer, leggiNegozio } from './api.ts'
import type { Negozio as Dati, Oggetto, Rarita, Utente } from './api.ts'
import type { Gesto } from './Avatar3D.tsx'
import { Banco } from './Pacchetti.tsx'
import { CartellinoRarita, FotoOggetto, Icona, Monete, Riparo, Scena } from './Pezzi.tsx'
import { Ritratto } from './Ritratto.tsx'
import { haAddosso, indossa, modifichePer } from './aspetto.ts'
import { useUtente } from './contesto.ts'
import { metteSid, soloDiSid } from './sid.ts'
import { messaggioDi, paroleDi, RARITA } from './testi.ts'
import './Negozio.css'

const Camerino = lazy(async () => {
  const scene = await import('./Scene3D.tsx')
  return { default: scene.Camerino }
})

const IN_VETRINA = 4 // il livello di Sid che prova le cose: sveglio e contento, anche se oggi il suo dorme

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

  async function rileggi() {
    try {
      setNegozio(await leggiNegozio())
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }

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
        await rileggi() // comprato poco fa da un altro schermo
      }
    }
    setInvio(false)
  }

  async function metti(oggetto: Oggetto, addosso: boolean) {
    setInvio(true)
    setErrore('')
    try {
      cambia(await cambiaUtente(modifichePer(utente, oggetto, addosso)))
      if (!addosso) {
        prova(null)
      }
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
    setInvio(false)
  }

  const perSid = scelto !== null && soloDiSid(scelto.posto)
  let avatar = utente.avatar
  let poster = utente.banner
  if (scelto?.posto === 'banner') {
    poster = scelto.id
  } else if (scelto !== null && !soloDiSid(scelto.posto)) {
    avatar = indossa(avatar, scelto.posto, scelto.id)
  }

  let sid = null
  if (perSid) {
    sid = { sid: IN_VETRINA, vestiti: metteSid(utente.sid, scelto, true) }
  }

  return (
    <Scena
      luogo="shop"
      titolo="Shop"
      classe="negozio"
      accanto={
        <Link className="bottone" to="/fish">
          Go fishing
        </Link>
      }
    >
      <div className="bottega">
        <main>
          {negozio === null && errore === '' && <p role="status">Opening the shop…</p>}
          {negozio !== null && (
            <>
              <Banco dopo={rileggi} />
              <Armadio negozio={negozio} utente={utente} scelto={scelto} prova={prova} />
            </>
          )}
        </main>
        <aside className="camerino" aria-label="Fitting room">
          <div className="specchio">
            {/* un'immagine sua la vede solo nel profilo: qui il muro resta vuoto */}
            {poster !== '' && poster !== 'caricato' && <div className={'poster ' + poster} />}
            <Riparo invece={<Ritratto soggetto={{ avatar }} nome={utente.soprannome} />}>
              <Suspense fallback={null}>
                <Camerino avatar={avatar} sid={sid} gesto={gesto} girato={girato} />
              </Suspense>
            </Riparo>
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
                <span className="lungo"> You earn coins for every minute you study.</span>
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

// ---------- L'armadio ----------

// dall'alto in basso, poi il ripiano di Sid. I segreti e i regali di compleanno non ci sono: non si comprano
const RIPIANI: Rarita[] = ['leggendario', 'epico', 'raro', 'non_comune', 'comune']

const POCHE_MONETE = 300 // con meno di così quasi tutto è ancora caro: le cose gratis stanno per prime

// le cose del negoziante, che riempiono i posti vuoti: non si comprano, quindi non hanno il cartellino
const INGOMBRI: Record<string, string[]> = {
  leggendario: ['/negozio/bottega/cactus.webp', '/oggetti/mappamondo.webp'],
  non_comune: ['/negozio/bottega/matite.webp', '/negozio/bottega/scatole.webp'],
  sid: ['/negozio/bottega/scatole.webp'],
  gratis: ['/negozio/bottega/lattine.webp'],
}
const SOPRA_ALL_ARMADIO = [
  '/oggetti/pianta.webp',
  '/negozio/bottega/scatole.webp',
  '/oggetti/giradischi.webp',
  '/negozio/bottega/lattine.webp',
  '/oggetti/orologio.webp',
]

interface ProprietaArmadio {
  negozio: Dati
  utente: Utente
  scelto: Oggetto | null
  prova: (oggetto: Oggetto) => void
}

/** Tutti gli oggetti sono una scelta sola: dalla tastiera le frecce passano da uno all'altro, e Tab va alla cassa. */
function Armadio(props: ProprietaArmadio) {
  const { oggetti } = props.negozio
  // si decide entrando: se cambiasse dopo un acquisto, i ripiani si sposterebbero sotto il dito
  const [gratisInAlto] = useState(props.utente.monete < POCHE_MONETE)
  return (
    <div className="armadio" role="radiogroup" aria-label="Things to try on">
      <div className="in-cima" aria-hidden="true">
        {SOPRA_ALL_ARMADIO.map((foto) => (
          <img key={foto} src={foto} width="224" height="224" alt="" />
        ))}
      </div>
      {gratisInAlto && <RipianoGratis {...props} />}
      {RIPIANI.map((rarita) => (
        <section key={rarita} data-ripiano={rarita} aria-label={RARITA[rarita].nome}>
          <h2>
            <CartellinoRarita rarita={rarita} />
          </h2>
          <Ripiano
            {...props}
            nome={rarita}
            oggetti={oggetti.filter(
              (uno) => uno.rarita === rarita && inVendita(uno) && !soloDiSid(uno.posto),
            )}
          />
        </section>
      ))}
      <section data-ripiano="sid" aria-label="For Sid">
        <h2>
          <span className="rarita sid">For Sid</span>
        </h2>
        <Ripiano
          {...props}
          nome="sid"
          oggetti={oggetti.filter((uno) => inVendita(uno) && soloDiSid(uno.posto))}
        />
      </section>
      {!gratisInAlto && <RipianoGratis {...props} />}
    </div>
  )
}

function inVendita(oggetto: Oggetto): boolean {
  return oggetto.prezzo !== null && !oggetto.gratis
}

function RipianoGratis(props: ProprietaArmadio) {
  return (
    <section data-ripiano="gratis" aria-label="Free for everyone">
      <h2>
        <span className="rarita gratis">Help yourself: free for everyone</span>
      </h2>
      <Ripiano {...props} nome="gratis" oggetti={props.negozio.oggetti.filter((uno) => uno.gratis)} />
    </section>
  )
}

function Ripiano(props: ProprietaArmadio & { nome: string; oggetti: Oggetto[] }) {
  const ingombri = INGOMBRI[props.nome] ?? []
  return (
    <ul className="ripiano">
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
      {ingombri.map((foto) => (
        <li key={foto} className="ingombro" aria-hidden="true">
          <img src={foto} width="224" height="224" alt="" loading="lazy" />
        </li>
      ))}
    </ul>
  )
}

function Cartellino({ oggetto, mio, addosso }: { oggetto: Oggetto; mio: boolean; addosso: boolean }) {
  if (addosso) {
    return <span className="prezzo mio">{paroleDi(oggetto).inBreve}</span>
  }
  if (mio) {
    return <span className="prezzo mio">Yours</span>
  }
  return (
    <span className="prezzo">
      <Monete quante={oggetto.prezzo!} />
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
  const mancano = oggetto.prezzo! - utente.monete // sugli scaffali tutto ha un prezzo
  const eUnPoster = oggetto.posto === 'banner'
  const perSid = soloDiSid(oggetto.posto)

  const parole = paroleDi(oggetto)
  let frase = perSid ? 'Sid is trying it on.' : 'Trying it on.'
  if (addosso) {
    frase = parole.addosso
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
            Buy for <Monete quante={oggetto.prezzo!} />
          </button>
        )}
        {mio && !addosso && (
          <button className="bottone" disabled={invio} onClick={() => props.metti(true)}>
            {parole.metti}
          </button>
        )}
        {mio && addosso && (
          <button className="bottone chiaro" disabled={invio} onClick={() => props.metti(false)}>
            {parole.togli}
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

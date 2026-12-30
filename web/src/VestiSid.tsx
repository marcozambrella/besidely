// La pagina di Sid: il percorso dei premi, un giorno di streak dopo l'altro, e le cose della persona che stanno bene
// anche a lui. Tutto si prova subito, a colori, anche quello che deve ancora arrivare.
import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { cambiaUtente, leggiNegozio, leggiProgressi } from './api.ts'
import type { Oggetto, Progressi } from './api.ts'
import type { Gesto } from './animazioni.ts'
import { useUtente } from './contesto.ts'
import { Icona, Riparo, Scena } from './Pezzi.tsx'
import { Ritratto } from './Ritratto.tsx'
import {
  DELLA_BOTTEGA,
  IN_COMUNE,
  IN_VETRINA,
  inPezzi,
  metteSid,
  PREMI,
  segnaVisti,
  sidDi,
  sidIndossa,
} from './sid.ts'
import type { Premio } from './sid.ts'
import { messaggioDi } from './testi.ts'
import './Profilo.css'
import './VestiSid.css'

const SoloSid = lazy(async () => {
  const scene = await import('./Scene3D.tsx')
  return { default: scene.SoloSid }
})

const FESTA = 2200 // millisecondi

export default function VestiSid() {
  const { utente, cambia } = useUtente()
  const [progressi, setProgressi] = useState<Progressi | null>(null)
  const [posseduti, setPosseduti] = useState<string[]>([])
  const [scelto, setScelto] = useState<Oggetto | null>(null)
  const [gesto, setGesto] = useState<Gesto | null>(null)
  const [invio, setInvio] = useState(false)
  const [errore, setErrore] = useState('')
  const figurine = useRef<HTMLDivElement>(null)

  useEffect(() => {
    async function carica() {
      try {
        const nuovi = await leggiProgressi() // prima lui: è qui che il server consegna i premi
        setPosseduti((await leggiNegozio()).posseduti)
        setProgressi(nuovi)
        if (nuovi.premi_nuovi.length > 0) {
          segnaVisti()
        }
      } catch (guasto) {
        setErrore(messaggioDi(guasto))
      }
    }
    carica()
  }, [])

  /** I tasti spariscono appena si è scelto: chi usa la tastiera riparte dalla figurina che stava guardando. */
  function tornaAllaFigurina() {
    const scelta = figurine.current!.querySelector<HTMLInputElement>('input:checked')!
    scelta.focus({ preventScroll: true }) // la pagina resta dov'è
  }

  async function metti(oggetto: Oggetto, addosso: boolean) {
    tornaAllaFigurina()
    setInvio(true)
    setErrore('')
    try {
      cambia(await cambiaUtente({ sid: metteSid(utente.sid, oggetto, addosso) }))
      setScelto(null)
      if (addosso) {
        setGesto('festeggia')
        setTimeout(() => setGesto(null), FESTA)
      }
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
    setInvio(false)
  }

  function basta() {
    tornaAllaFigurina()
    setScelto(null)
  }

  const suoi: Oggetto[] = []
  for (const oggetto of DELLA_BOTTEGA) {
    if (posseduti.includes(oggetto.id)) {
      suoi.push(...inPezzi(oggetto))
    }
  }
  const inComune = IN_COMUNE.filter((oggetto) => posseduti.includes(oggetto.id))

  return (
    <Scena
      luogo="profile"
      titolo="Sid"
      classe="palco profilo vesti-sid"
      prima={
        <Link className="chiudi" to="/profile" replace aria-label="Back to your profile">
          <Icona disegno="M15 5l-7 7 7 7" />
        </Link>
      }
    >
      {errore !== '' && (
        <p className="errore avviso" role="alert">
          {errore}
        </p>
      )}
      {progressi !== null && (
        <>
          <Specchio progressi={progressi} scelto={scelto} gesto={gesto} />
          <main className="cartellino modulo">
            <Scelta
              oggetto={scelto}
              mio={scelto !== null && posseduti.includes(scelto.id)}
              addosso={scelto !== null && sidIndossa(utente.sid, scelto)}
              streak={progressi.streak}
              invio={invio}
              metti={metti}
              basta={basta}
            />
            <div role="radiogroup" aria-label="Things to try on Sid" ref={figurine}>
              <h2>Streak path</h2>
              <p>
                {progressi.streak === 0
                  ? 'Study today and your path starts here. What you unlock stays yours forever.'
                  : `You're on day ${progressi.streak}. What you unlock stays yours forever.`}
              </p>
              <ol className="percorso">
                {PREMI.map((premio) => (
                  <Tappa
                    key={premio.id}
                    premio={premio}
                    mio={posseduti.includes(premio.id)}
                    addosso={sidIndossa(utente.sid, premio)}
                    streak={progressi.streak}
                    scelto={scelto?.id === premio.id}
                    prova={setScelto}
                  />
                ))}
              </ol>
              <h2>His own things</h2>
              <p>
                Flames, effects, shorts and shoes just for him. <Link to="/shop">Find more in the shop</Link>
              </p>
              <Cose oggetti={suoi} scelto={scelto} prova={setScelto} />
              <h2>Yours to share</h2>
              <p>Your glasses, scarf, tie and bow fit Sid too, and you can both wear them.</p>
              <Cose oggetti={inComune} scelto={scelto} prova={setScelto} />
            </div>
          </main>
        </>
      )}
    </Scena>
  )
}

/** Sid dal vivo. Quando prova qualcosa è sveglio e a colori: si vede com'è davvero. */
function Specchio(props: { progressi: Progressi; scelto: Oggetto | null; gesto: Gesto | null }) {
  const { progressi, scelto } = props
  const { utente } = useUtente()
  let sid = sidDi(progressi.mascotte, utente.sid)
  if (scelto !== null) {
    sid = { sid: Math.max(sid.sid, 1), vestiti: metteSid(utente.sid, scelto, true) }
  }
  return (
    <div className="palchetto">
      <div className="personaggi">
        <Riparo invece={<Ritratto soggetto={sid} nome="Sid" />}>
          <Suspense fallback={null}>
            <SoloSid sid={sid} gesto={props.gesto} />
          </Suspense>
        </Riparo>
      </div>
    </div>
  )
}

function Scelta(props: {
  oggetto: Oggetto | null
  mio: boolean
  addosso: boolean
  streak: number
  invio: boolean
  metti: (oggetto: Oggetto, addosso: boolean) => void
  basta: () => void
}) {
  const { oggetto, mio, addosso, invio } = props
  if (oggetto === null) {
    return (
      <div className="scelta-sid">
        <div role="status">Pick anything to see it on Sid.</div>
      </div>
    )
  }
  let frase = "It's yours."
  if (addosso) {
    frase = 'Sid is wearing it.'
  } else if (!mio) {
    frase = 'Yours ' + traQuanto(oggetto as Premio, props.streak) + '.'
  }
  return (
    <div className="scelta-sid">
      <div role="status">
        <strong>{oggetto.nome}.</strong> {frase}
      </div>
      <div className="fila">
        {mio && !addosso && (
          <button className="bottone sole" disabled={invio} onClick={() => props.metti(oggetto, true)}>
            Put it on
          </button>
        )}
        {addosso && (
          <button className="bottone chiaro" disabled={invio} onClick={() => props.metti(oggetto, false)}>
            Take it off
          </button>
        )}
        <button className="link" onClick={props.basta}>
          {addosso ? 'Keep it' : 'Back to how he was'}
        </button>
      </div>
    </div>
  )
}

function traQuanto(premio: Premio, streak: number): string {
  const mancano = premio.giorni - streak
  if (mancano === 1) {
    return 'tomorrow'
  }
  return 'in ' + mancano + ' days'
}

/** Un premio del percorso: la linea che li unisce è piena fin dove si è arrivati. */
function Tappa(props: {
  premio: Premio
  mio: boolean
  addosso: boolean
  streak: number
  scelto: boolean
  prova: (oggetto: Oggetto) => void
}) {
  const { premio, mio, addosso } = props
  let stato = traQuanto(premio, props.streak)
  if (addosso) {
    stato = 'On Sid'
  } else if (mio) {
    stato = 'Yours'
  }
  return (
    <li className={mio ? 'preso' : undefined}>
      <Figurina oggetto={premio} scelto={props.scelto} prova={props.prova} />
      <span>
        <strong>{premio.nome}</strong>
        <small>{premio.giorni}-day streak</small>
      </span>
      <span className="stato">{stato}</span>
    </li>
  )
}

/** Quello che ha già, in tondo. */
function Cose(props: { oggetti: Oggetto[]; scelto: Oggetto | null; prova: (oggetto: Oggetto) => void }) {
  const { utente } = useUtente()
  const { oggetti, scelto } = props
  return (
    <ul className="in-comune">
      {oggetti.map((oggetto) => (
        <li key={oggetto.nome}>
          <Figurina
            oggetto={oggetto}
            scelto={scelto?.id === oggetto.id && scelto.posto === oggetto.posto}
            prova={props.prova}
          />
          <strong>{oggetto.nome}</strong>
          {sidIndossa(utente.sid, oggetto) && <span className="stato">On Sid</span>}
        </li>
      ))}
    </ul>
  )
}

/** Sid con addosso solo questo. */
function Figurina(props: { oggetto: Oggetto; scelto: boolean; prova: (oggetto: Oggetto) => void }) {
  const { oggetto } = props
  return (
    <label className="figurina" data-posto={oggetto.posto}>
      <input
        className="nascosto"
        type="radio"
        name="sid"
        aria-label={oggetto.nome}
        checked={props.scelto}
        onChange={() => props.prova(oggetto)}
      />
      <Ritratto soggetto={{ sid: IN_VETRINA, vestiti: metteSid({}, oggetto, true) }} nome={oggetto.nome} />
    </label>
  )
}

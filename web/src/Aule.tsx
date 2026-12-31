// Study Rooms: la facciata del palazzo. Ogni finestra è un'aula, e la luce è accesa dove adesso c'è qualcuno.
import { useCallback, useEffect, useState } from 'react'
import type { SubmitEvent } from 'react'
import { Link, useNavigate } from 'react-router'
import { apriAula, leggiAmici, leggiAule } from './api.ts'
import type { Amico, Aula } from './api.ts'
import { altriIn, chiCe, indirizzoAula, nomeAula, ultimaVolta } from './aule.ts'
import { Consigliere } from './Consigliere.tsx'
import { useUtente } from './contesto.ts'
import luoghi from './luoghi.json'
import { Fiammella, Finestra, Icona, Scena } from './Pezzi.tsx'
import { Ritratto } from './Ritratto.tsx'
import { codiceDa, messaggioDi } from './testi.ts'
import './Aule.css'

const OGNI_MEZZO_MINUTO = 30_000
const FACCE = 4 // quante persone stanno in una finestra
const ALTRI_MASSIMI = 5 // con me fanno sei
const POCHE_AULE = 2 // con tre o più il muro è già pieno
const PRIMA_I_FAMOSI = [...luoghi].reverse()

/** Le aule dei PDF salvati qui: uno "solo da leggere" sta in questo browser, e il server non lo conosce. */
async function auleConPdf(idUtente: string): Promise<(string | null)[]> {
  try {
    const { elencaLibri } = await import('./archivio.ts') // pesa, e quasi nessuno ne ha bisogno: si scarica qui
    const libri = await elencaLibri(idUtente)
    return libri.map((libro) => libro.aula)
  } catch {
    return [] // archivio vietato dal browser: le altre stanze si vedono lo stesso
  }
}

export default function Aule() {
  const { utente } = useUtente()
  const [aule, setAule] = useState<Aula[] | null>(null)
  const [conPdf, setConPdf] = useState<(string | null)[]>([])
  const [finestra, setFinestra] = useState<'persone' | 'codice' | null>(null)
  const [errore, setErrore] = useState('')

  const carica = useCallback(async () => {
    try {
      const tutte = await leggiAule()
      setAule(tutte) // l'elenco non aspetta i PDF: su certi browser l'archivio non risponde mai
      setErrore('')
      if (tutte.some((aula) => aula.nascosta)) {
        setConPdf(await auleConPdf(utente.id))
      }
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }, [utente.id])

  useEffect(() => {
    const primo = setTimeout(carica, 0)
    const giro = setInterval(carica, OGNI_MEZZO_MINUTO)
    return () => {
      clearTimeout(primo)
      clearInterval(giro)
    }
  }, [carica])

  // le stanze nate di passaggio restano fuori, tranne quelle dove ho messo un PDF
  const visibili = (aule ?? []).filter((aula) => !aula.nascosta || conPdf.includes(aula.id))

  return (
    <Scena
      luogo="rooms"
      titolo="Study Rooms"
      accanto={
        <button className="bottone sole" onClick={() => setFinestra('codice')}>
          Enter a code
        </button>
      }
    >
      {errore !== '' && (
        <p className="errore avviso" role="alert">
          {errore}
        </p>
      )}
      {aule === null && errore === '' && <p className="nascosto">Loading your study rooms</p>}
      <ul className="muro">
        {visibili.map((aula) => (
          <Vano key={aula.id} aula={aula} io={utente.id} />
        ))}
        {aule !== null && (
          <li className="vano">
            <div className="infisso">
              <div className="vetri persiane">
                <Icona disegno="M12 4v16M4 12h16" />
              </div>
            </div>
            <div className="targa">
              <button className="apri nome" onClick={() => setFinestra('persone')}>
                Open a new one
              </button>
              <span>Pick who studies in it</span>
            </div>
          </li>
        )}
        {aule !== null && visibili.length <= POCHE_AULE && <FinestreDeiLuoghi />}
      </ul>
      <Consigliere />
      {finestra === 'persone' && <FinestraPersone chiudi={() => setFinestra(null)} />}
      {finestra === 'codice' && <FinestraCodice chiudi={() => setFinestra(null)} />}
    </Scena>
  )
}

function Vano({ aula, io }: { aula: Aula; io: string }) {
  const dentro = chiCe(aula, io)
  const novita = dentro === '' ? ultimaVolta(aula.ultima_volta) : dentro
  let facce = altriIn(aula, io)
  if (aula.tipo === 'solo') {
    facce = aula.persone
  }
  return (
    <li className={dentro === '' ? 'vano' : 'vano accesa'}>
      <div className="infisso">
        <div className="vetri" aria-hidden="true">
          {facce.slice(0, FACCE).map((persona) => (
            <span key={persona.id} className={aula.dentro.includes(persona.id) ? 'dentro' : ''}>
              <Ritratto soggetto={{ avatar: persona.avatar }} nome={persona.soprannome} />
            </span>
          ))}
        </div>
      </div>
      <div className="targa">
        <Link className="apri nome" to={indirizzoAula(aula.id)}>
          {nomeAula(aula, io)}
        </Link>
        {novita !== '' && <span>{novita}</span>}
        {aula.streak !== null && aula.streak > 0 && <Fiammella streak={aula.streak} />}
      </div>
    </li>
  )
}

/** Per chi è appena arrivato: i luoghi dove si può studiare. Si apre la propria aula, con quel luogo proposto. */
function FinestreDeiLuoghi() {
  return (
    <li className="altrove">
      <h2>Where do you want to study?</h2>
      <ul>
        {PRIMA_I_FAMOSI.map((luogo) => (
          <li key={luogo.id} className="vano">
            <div className="infisso">
              <div className="vetri">
                <img
                  src={'/luoghi/piccole/' + luogo.id + '.webp'}
                  width="360"
                  height="225"
                  alt=""
                  loading="lazy"
                />
              </div>
            </div>
            <div className="targa">
              <Link
                className="apri nome"
                to={indirizzoAula(null)}
                state={{ luogo: luogo.id }}
                aria-label={luogo.invito}
              >
                {luogo.nome}
              </Link>
            </div>
          </li>
        ))}
      </ul>
    </li>
  )
}

// ---------- Le due finestre ----------

/** Un'aula per più persone: se quell'insieme ce l'ha già, si apre la sua. */
function FinestraPersone({ chiudi }: { chiudi: () => void }) {
  const vai = useNavigate()
  const [amici, setAmici] = useState<Amico[] | null>(null)
  const [scelti, setScelti] = useState<string[]>([])
  const [invio, setInvio] = useState(false)
  const [errore, setErrore] = useState('')

  useEffect(() => {
    leggiAmici()
      .then(setAmici)
      .catch((guasto) => setErrore(messaggioDi(guasto)))
  }, [])

  function spunta(id: string) {
    if (scelti.includes(id)) {
      setScelti(scelti.filter((altro) => altro !== id))
    } else {
      setScelti([...scelti, id])
    }
  }

  async function manda(evento: SubmitEvent) {
    evento.preventDefault()
    setInvio(true)
    try {
      const aula = await apriAula(scelti)
      vai(indirizzoAula(aula.id))
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
      setInvio(false)
    }
  }

  return (
    <Finestra titolo="Who studies in it?" chiudi={chiudi}>
      <p>Pick one to five friends. The room, and what you put in it, is just for the ones you pick.</p>
      {amici !== null && amici.length === 0 && (
        <p>
          You need a friend first. <Link to="/friends">Add one with their code.</Link>
        </p>
      )}
      <form className="chi-studia" onSubmit={manda}>
        <ul>
          {(amici ?? []).map((amico) => {
            const scelto = scelti.includes(amico.id)
            return (
              <li key={amico.id}>
                <label>
                  <input
                    type="checkbox"
                    checked={scelto}
                    disabled={!scelto && scelti.length === ALTRI_MASSIMI}
                    onChange={() => spunta(amico.id)}
                  />
                  <Ritratto soggetto={{ avatar: amico.avatar }} nome={amico.soprannome} />
                  {amico.soprannome}
                </label>
              </li>
            )
          })}
        </ul>
        {errore !== '' && (
          <p className="errore" role="alert">
            {errore}
          </p>
        )}
        <button className="bottone" disabled={invio || scelti.length === 0}>
          Open the room
        </button>
      </form>
    </Finestra>
  )
}

function FinestraCodice({ chiudi }: { chiudi: () => void }) {
  const vai = useNavigate()
  const [codice, setCodice] = useState('')

  function entra(evento: SubmitEvent) {
    evento.preventDefault()
    vai('/room/' + encodeURIComponent(codice.trim()), { state: { da: '/rooms' } })
  }

  return (
    <Finestra titolo="Got a room code?" chiudi={chiudi}>
      <form className="campo" onSubmit={entra}>
        <label htmlFor="codice-stanza">The code a friend sent you</label>
        <input
          id="codice-stanza"
          required
          maxLength={200}
          autoComplete="off"
          autoCapitalize="characters"
          placeholder="OTTER-4821"
          value={codice}
          onChange={(evento) => setCodice(codiceDa(evento.target.value))}
        />
        <button className="bottone">Find the room</button>
      </form>
    </Finestra>
  )
}

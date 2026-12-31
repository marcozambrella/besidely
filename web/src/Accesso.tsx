// Le pagine di chi è fuori: iscriversi ed entrare.
import { lazy, Suspense, useEffect, useState } from 'react'
import type { ReactNode, SubmitEvent } from 'react'
import { Link, useLocation } from 'react-router'
import { accedi, cambiaUtente, registrati } from './api.ts'
import type { Anno, Livello, Utente } from './api.ts'
import { aspettoACaso } from './aspetto.ts'
import { messaggioDi } from './testi.ts'
import { CampoGiudici, Riparo } from './Pezzi.tsx'
import './Accesso.css'

const Benvenuto = lazy(() => import('./Scene3D.tsx'))

// Una voce sola per scuola e anno: 'high_school' o 'college', uno spazio, l'anno
const ANNI_SUPERIORI = [
  { valore: 'high_school freshman', testo: 'Freshman (9th grade)' },
  { valore: 'high_school sophomore', testo: 'Sophomore (10th grade)' },
  { valore: 'high_school junior', testo: 'Junior (11th grade)' },
  { valore: 'high_school senior', testo: 'Senior (12th grade)' },
]
const ANNI_COLLEGE = [
  { valore: 'college freshman', testo: 'College freshman' },
  { valore: 'college sophomore', testo: 'College sophomore' },
  { valore: 'college junior', testo: 'College junior' },
  { valore: 'college senior', testo: 'College senior' },
  { valore: 'college graduate', testo: 'Graduate student' },
]

/** Usata anche nel profilo. */
export function SceltaAnno({ scuola, cambia }: { scuola: string; cambia: (scuola: string) => void }) {
  return (
    <label className="campo">
      <span>School year</span>
      <select required value={scuola} onChange={(evento) => cambia(evento.target.value)}>
        <option value="" disabled>
          Choose one
        </option>
        <optgroup label="High school">
          {ANNI_SUPERIORI.map((voce) => (
            <option key={voce.valore} value={voce.valore}>
              {voce.testo}
            </option>
          ))}
        </optgroup>
        <optgroup label="College">
          {ANNI_COLLEGE.map((voce) => (
            <option key={voce.valore} value={voce.valore}>
              {voce.testo}
            </option>
          ))}
        </optgroup>
      </select>
    </label>
  )
}

interface ProprietaIngresso {
  titolo: string
  frase: string
  invitato: boolean // arriva dal link di una stanza: ci va appena entra
  children: ReactNode
}

/** La cornice comune: a sinistra i tre personaggi sul ripiano, a destra il cartellino con il modulo. */
function Ingresso({ titolo, frase, invitato, children }: ProprietaIngresso) {
  const { pathname, search } = useLocation()
  useEffect(() => {
    document.title = titolo + ' · Besidely'
  }, [titolo])
  return (
    <div className="scena palco accesso" data-luogo="friends">
      <div className="velo" />
      <header className="testata">
        <p className="insegna marchio">Besidely</p>
        <Link className="bottone sole" to="/demo">
          Try the demo
        </Link>
      </header>
      <div className="accoglienza">
        <div className="personaggi">
          <img className="ferma" src="/scene/benvenuto.webp" alt="" />
          <Riparo>
            <Suspense fallback={null}>
              <Benvenuto frase={frase} />
            </Suspense>
          </Riparo>
        </div>
        {invitato && (
          <>
            <p className="motto">You're invited to a study room.</p>
            <p className="cosa-si-fa">
              Create a free account or log in, and you go straight there. It's a 3D room for up to six, with
              voice, video and a whiteboard.
            </p>
            {pathname === '/join' && (
              <p className="altrimenti subito">
                Already have an account? <Link to={'/login' + search}>Log in</Link>
              </p>
            )}
          </>
        )}
        {!invitato && (
          <>
            <p className="motto">Study beside your friends, wherever they are.</p>
            <p className="cosa-si-fa">
              3D study rooms for up to six, with voice, video and a whiteboard. Drop in a PDF and the AI makes
              quizzes, flashcards and answers with page numbers. The demo needs no account.
            </p>
          </>
        )}
      </div>
      <main className="cartellino modulo">
        <h1>{titolo}</h1>
        {children}
      </main>
    </div>
  )
}

/** Il valore arriva solo quando si smette di scrivere: così il cartello non cambia a ogni lettera. */
function useCalmo(valore: string): string {
  const [calmo, setCalmo] = useState(valore)
  useEffect(() => {
    const attesa = setTimeout(() => setCalmo(valore), 700)
    return () => clearTimeout(attesa)
  }, [valore])
  return calmo
}

function CampoEmail({ valore, cambia }: { valore: string; cambia: (valore: string) => void }) {
  return (
    <label className="campo">
      <span>Email</span>
      <input
        type="email"
        required
        maxLength={200}
        autoComplete="email"
        value={valore}
        onChange={(evento) => cambia(evento.target.value)}
      />
    </label>
  )
}

function CampoPassword(props: { valore: string; cambia: (valore: string) => void; nuova: boolean }) {
  const [visibile, setVisibile] = useState(false)
  return (
    <div className="campo">
      <label htmlFor="password">Password</label>
      <div className="password">
        <input
          id="password"
          type={visibile ? 'text' : 'password'}
          required
          minLength={props.nuova ? 8 : 1}
          maxLength={200}
          autoComplete={props.nuova ? 'new-password' : 'current-password'}
          aria-describedby={props.nuova ? 'regola-password' : undefined}
          value={props.valore}
          onChange={(evento) => props.cambia(evento.target.value)}
        />
        <button type="button" className="link" onClick={() => setVisibile(!visibile)}>
          {visibile ? 'Hide' : 'Show'}
          <span className="nascosto"> password</span>
        </button>
      </div>
      {props.nuova && <small id="regola-password">At least 8 characters.</small>}
    </div>
  )
}

/** L'account ormai c'è: se l'aspetto non si salva si entra lo stesso, con quello di partenza. */
async function conUnAspetto(utente: Utente): Promise<Utente> {
  try {
    return await cambiaUtente({ avatar: aspettoACaso() })
  } catch {
    return utente
  }
}

interface ProprietaAccesso {
  entra: (utente: Utente) => void
  invitato: boolean
}

export function Iscriviti({ entra, invitato }: ProprietaAccesso) {
  const { search } = useLocation() // l'invito, se c'è: va portato anche di là
  const [soprannome, setSoprannome] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [nascita, setNascita] = useState('')
  const [scuola, setScuola] = useState('')
  const [codiceGiudici, setCodiceGiudici] = useState('')
  const [invio, setInvio] = useState(false)
  const [errore, setErrore] = useState('')

  const nome = useCalmo(soprannome.trim())
  let frase = "Hi! What's your name?"
  if (nome.length >= 2) {
    frase = 'Hi ' + nome + '!'
  }

  async function manda(evento: SubmitEvent) {
    evento.preventDefault()
    setInvio(true)
    setErrore('')
    const [livello, anno] = scuola.split(' ')
    try {
      const utente = await registrati({
        email: email.trim(),
        password,
        soprannome: soprannome.trim(),
        nascita,
        livello: livello as Livello,
        anno: anno as Anno,
        fuso: Intl.DateTimeFormat().resolvedOptions().timeZone,
        codice_giudici: codiceGiudici.trim(),
      })
      entra(await conUnAspetto(utente))
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
      setInvio(false)
    }
  }

  return (
    <Ingresso titolo="Create your account" frase={frase} invitato={invitato}>
      <form onSubmit={manda}>
        <label className="campo">
          <span>Nickname</span>
          <input
            required
            minLength={2}
            maxLength={24}
            autoComplete="nickname"
            value={soprannome}
            onChange={(evento) => setSoprannome(evento.target.value)}
          />
          <small>This is what your friends see.</small>
        </label>

        <div className="campo eta">
          <label htmlFor="nascita">Date of birth</label>
          <p id="regola-eta">You must be 16 or older to use Besidely.</p>
          <input
            id="nascita"
            type="date"
            required
            min="1900-01-01"
            autoComplete="bday"
            aria-describedby="regola-eta"
            value={nascita}
            onChange={(evento) => setNascita(evento.target.value)}
          />
        </div>

        <CampoEmail valore={email} cambia={setEmail} />
        <CampoPassword valore={password} cambia={setPassword} nuova />

        <SceltaAnno scuola={scuola} cambia={setScuola} />

        <CampoGiudici valore={codiceGiudici} cambia={setCodiceGiudici} />

        {errore !== '' && (
          <p className="errore" role="alert">
            {errore}
          </p>
        )}
        <button className="bottone" disabled={invio}>
          {invio ? 'Creating your account…' : 'Create account'}
        </button>
      </form>
      <p className="altrimenti">
        Already have an account? <Link to={'/login' + search}>Log in</Link>
      </p>
      <p className="altrimenti">
        <Link to="/privacy">What we save and who sees it</Link>
      </p>
    </Ingresso>
  )
}

export function Entra({ entra, invitato }: ProprietaAccesso) {
  const { search } = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [invio, setInvio] = useState(false)
  const [errore, setErrore] = useState('')

  async function manda(evento: SubmitEvent) {
    evento.preventDefault()
    setInvio(true)
    setErrore('')
    try {
      entra(await accedi(email.trim(), password))
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
      setInvio(false)
    }
  }

  return (
    <Ingresso titolo="Log in" frase="Welcome back!" invitato={invitato}>
      <form onSubmit={manda}>
        <CampoEmail valore={email} cambia={setEmail} />
        <CampoPassword valore={password} cambia={setPassword} nuova={false} />
        {errore !== '' && (
          <p className="errore" role="alert">
            {errore}
          </p>
        )}
        <button className="bottone" disabled={invio}>
          {invio ? 'Logging in…' : 'Log in'}
        </button>
      </form>
      <p className="altrimenti">
        New here? <Link to={'/join' + search}>Create an account</Link>
      </p>
    </Ingresso>
  )
}

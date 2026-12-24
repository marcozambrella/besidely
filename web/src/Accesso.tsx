// Le pagine di chi è fuori: iscriversi ed entrare. In fondo, la scelta di un nome nuovo se il vecchio non va bene.
import { lazy, Suspense, useEffect, useState } from 'react'
import type { ReactNode, SubmitEvent } from 'react'
import { Link } from 'react-router'
import { accedi, cambiaUtente, registrati } from './api.ts'
import type { Anno, Livello, Utente } from './api.ts'
import { Panorama } from './Pezzi.tsx'
import { messaggioDi } from './testi.ts'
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

/** La cornice comune: a sinistra i tre personaggi sul ripiano, a destra il cartellino con il modulo. */
function Ingresso({ titolo, frase, children }: { titolo: string; frase: string; children: ReactNode }) {
  useEffect(() => {
    document.title = titolo + ' · Besidely'
  }, [titolo])
  return (
    <div className="scena palco accesso" data-luogo="salotto">
      <Panorama luogo="salotto" />
      <header className="testata">
        <p className="insegna marchio">Besidely</p>
        <Link className="bottone sole" to="/demo">
          Try the demo
        </Link>
      </header>
      <div className="accoglienza">
        <div className="personaggi">
          <Suspense fallback={null}>
            <Benvenuto frase={frase} />
          </Suspense>
        </div>
        <p className="motto">Study beside your friends, wherever they are.</p>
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

export function Iscriviti({ entra }: { entra: (utente: Utente) => void }) {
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
      entra(utente)
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
      setInvio(false)
    }
  }

  return (
    <Ingresso titolo="Create your account" frase={frase}>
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

        <label className="campo">
          <span>Email</span>
          <input
            type="email"
            required
            maxLength={200}
            autoComplete="email"
            value={email}
            onChange={(evento) => setEmail(evento.target.value)}
          />
        </label>
        <CampoPassword valore={password} cambia={setPassword} nuova />

        <SceltaAnno scuola={scuola} cambia={setScuola} />

        <details>
          <summary>I have a judge code</summary>
          <label className="campo">
            <span className="nascosto">Judge code</span>
            <input
              maxLength={100}
              autoComplete="off"
              value={codiceGiudici}
              onChange={(evento) => setCodiceGiudici(evento.target.value)}
            />
          </label>
        </details>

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
        Already have an account? <Link to="/login">Log in</Link>
      </p>
    </Ingresso>
  )
}

export function Entra({ entra }: { entra: (utente: Utente) => void }) {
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
    <Ingresso titolo="Log in" frase="Welcome back!">
      <form onSubmit={manda}>
        <label className="campo">
          <span>Email</span>
          <input
            type="email"
            required
            maxLength={200}
            autoComplete="email"
            value={email}
            onChange={(evento) => setEmail(evento.target.value)}
          />
        </label>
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
        New here? <Link to="/join">Create an account</Link>
      </p>
    </Ingresso>
  )
}

/** Il soprannome è stato segnalato e contiene una parolaccia: prima di tutto il resto se ne sceglie un altro. */
export function NomeNuovo({ fatto }: { fatto: (utente: Utente) => void }) {
  const [soprannome, setSoprannome] = useState('')
  const [invio, setInvio] = useState(false)
  const [errore, setErrore] = useState('')

  async function manda(evento: SubmitEvent) {
    evento.preventDefault()
    setInvio(true)
    setErrore('')
    try {
      fatto(await cambiaUtente({ soprannome: soprannome.trim() }))
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
      setInvio(false)
    }
  }

  return (
    <Ingresso titolo="Pick a new nickname" frase="Let's fix your name tag">
      <p>Your nickname was reported and it isn't allowed here. Pick a different one to keep going.</p>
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
        </label>
        {errore !== '' && (
          <p className="errore" role="alert">
            {errore}
          </p>
        )}
        <button className="bottone" disabled={invio}>
          Save nickname
        </button>
      </form>
    </Ingresso>
  )
}

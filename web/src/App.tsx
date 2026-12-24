// Il punto di partenza del sito: sveglia il server, guarda se la persona è già entrata e sceglie la schermata.
import { lazy, Suspense, useEffect, useState } from 'react'
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router'
import { ACCESSO_SCADUTO, ErroreServer, haAccesso, leggiUtente, svegliaServer } from './api.ts'
import type { Utente } from './api.ts'
import { Entra, Iscriviti, NomeNuovo } from './Accesso.tsx'
import Amici from './Amici.tsx'
import Esplora from './Esplora.tsx'
import Gruppi from './Gruppi.tsx'
import Gruppo from './Gruppo.tsx'
import Profilo from './Profilo.tsx'
import { Fotografo } from './Ritratto.tsx'
import Tour from './Tour.tsx'
import { ContestoUtente } from './contesto.ts'
import { messaggioDi } from './testi.ts'

const Demo = lazy(() => import('./Demo.tsx'))

export default function App() {
  return (
    <BrowserRouter>
      <DaCapo />
      <Routes>
        {/* la demo sta fuori da tutto il resto: non deve aspettare il server */}
        <Route
          path="/demo"
          element={
            <Suspense fallback={null}>
              <Demo />
            </Suspense>
          }
        />
        <Route path="*" element={<ConAccesso />} />
      </Routes>
    </BrowserRouter>
  )
}

/** Ogni pagina nuova si guarda dall'inizio: il browser terrebbe l'altezza a cui era quella di prima. */
function DaCapo() {
  const { pathname } = useLocation()
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [pathname])
  return null
}

function ConAccesso() {
  const [utente, setUtente] = useState<Utente | null>(null)
  const [aspetta, setAspetta] = useState(haAccesso)
  const [errore, setErrore] = useState('')
  const [tentativo, setTentativo] = useState(0)

  useEffect(() => {
    async function carica() {
      try {
        setUtente(await leggiUtente())
        setAspetta(false)
      } catch (guasto) {
        if (guasto instanceof ErroreServer && guasto.codice === 'accesso_scaduto') {
          setAspetta(false)
        } else {
          setErrore(messaggioDi(guasto))
        }
      }
    }
    if (haAccesso()) {
      carica()
    } else {
      svegliaServer().catch(() => {}) // se dorme lo dirà il modulo, quando serve
    }
  }, [tentativo])

  useEffect(() => {
    const esce = () => setUtente(null)
    window.addEventListener(ACCESSO_SCADUTO, esce)
    return () => window.removeEventListener(ACCESSO_SCADUTO, esce)
  }, [])

  // le impostazioni di lettura valgono per tutta la pagina
  useEffect(() => {
    const radice = document.documentElement
    radice.dataset.carattere = String(utente?.preferenze.carattere ?? 'normale')
    radice.dataset.calma = utente?.preferenze.calma === true ? 'si' : 'no'
  }, [utente])

  if (aspetta) {
    return (
      <Risveglio
        errore={errore}
        riprova={() => {
          setErrore('')
          setTentativo(tentativo + 1)
        }}
      />
    )
  }
  if (utente === null) {
    return (
      <Routes>
        <Route path="/login" element={<Entra entra={setUtente} />} />
        <Route path="/join" element={<Iscriviti entra={setUtente} />} />
        <Route path="*" element={<Navigate to="/join" replace />} />
      </Routes>
    )
  }
  if (utente.nome_da_cambiare) {
    return <NomeNuovo fatto={setUtente} />
  }
  return (
    <ContestoUtente value={{ utente, cambia: setUtente, fuori: () => setUtente(null) }}>
      <Routes>
        <Route path="/friends" element={<Amici />} />
        <Route path="/groups" element={<Gruppi />} />
        <Route path="/groups/:id" element={<Gruppo />} />
        <Route path="/explore" element={<Esplora />} />
        <Route path="/profile" element={<Profilo />} />
        <Route path="/profile/:id" element={<Profilo />} />
        {/* la home arriva dopo: per ora si parte dagli amici */}
        <Route path="*" element={<Navigate to="/friends" replace />} />
      </Routes>
      {utente.preferenze.tour !== true && <Tour />}
      <Fotografo />
    </ContestoUtente>
  )
}

function Risveglio({ errore, riprova }: { errore: string; riprova: () => void }) {
  return (
    <main className="risveglio">
      <h1>Besidely</h1>
      {errore === '' && (
        <p role="status">Getting your room ready. The first visit can take about a minute.</p>
      )}
      {errore !== '' && (
        <>
          <p role="alert">{errore}</p>
          <button className="bottone" onClick={riprova}>
            Try again
          </button>
        </>
      )}
    </main>
  )
}

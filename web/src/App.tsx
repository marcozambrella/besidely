// Il punto di partenza del sito: sveglia il server, guarda se la persona è già entrata e sceglie la schermata.
import { lazy, Suspense, useEffect, useLayoutEffect, useState } from 'react'
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router'
import { ACCESSO_SCADUTO, ErroreServer, haAccesso, leggiUtente, svegliaServer } from './api.ts'
import type { Utente } from './api.ts'
import { Entra, Iscriviti, NomeNuovo } from './Accesso.tsx'
import Amici from './Amici.tsx'
import { ChiamateInArrivo } from './ChiamateInArrivo.tsx'
import Esplora from './Esplora.tsx'
import { Filtri } from './Filtri.tsx'
import Gruppi from './Gruppi.tsx'
import Gruppo from './Gruppo.tsx'
import Negozio from './Negozio.tsx'
import Pesca from './Pesca.tsx'
import Profilo from './Profilo.tsx'
import Statistiche from './Statistiche.tsx'
import { Fotografo } from './Ritratto.tsx'
import Tour from './Tour.tsx'
import { ContestoUtente } from './contesto.ts'
import { applicaPreferenze, ContestoPreferenze, leggiPreferenze, salvaTraPoco } from './preferenze.ts'
import type { Preferenze } from './preferenze.ts'
import { useStrada } from './strada.ts'
import { messaggioDi } from './testi.ts'

const Demo = lazy(() => import('./Demo.tsx'))
// la stanza porta con sé LiveKit e il 3D: si scarica solo quando serve
const PaginaStanza = lazy(() => import('./PaginaStanza.tsx'))
const ApriStanza = lazy(async () => {
  const pagina = await import('./PaginaStanza.tsx')
  return { default: pagina.ApriStanza }
})

// questi due portano con sé il lettore di PDF
const Appunti = lazy(() => import('./Appunti.tsx'))
const DocumentoAperto = lazy(() => import('./DocumentoAperto.tsx'))

const NIENTE = {} // le preferenze di chi non è ancora entrato

const CASA = '/friends' // la home arriva dopo: per ora si parte dagli amici

// chi apre il collegamento a una stanza senza essere entrato ci arriva dopo l'iscrizione
let partenza = CASA
if (window.location.pathname.startsWith('/room/')) {
  partenza = window.location.pathname
}

export default function App() {
  return (
    <BrowserRouter>
      <DaCapo />
      <Filtri />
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
  const { pathname } = useLocation()
  const { entra } = useStrada()
  const [utente, setUtente] = useState<Utente | null>(null)
  const [aspetta, setAspetta] = useState(haAccesso)
  const [errore, setErrore] = useState('')
  const [erroreScelte, setErroreScelte] = useState('') // le preferenze non salvate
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

  // il collegamento vale una volta sola: arrivati alla stanza, da lì in poi si riparte da casa
  useEffect(() => {
    if (utente !== null && pathname === partenza) {
      partenza = CASA
    }
  }, [utente, pathname])

  const salvate = utente === null ? NIENTE : utente.preferenze
  useLayoutEffect(() => applicaPreferenze(leggiPreferenze(salvate)), [salvate])

  /** La pagina cambia subito; il server lo sa poco dopo. */
  function preferisci(modifica: Partial<Preferenze>) {
    const nuove = { ...salvate, ...modifica }
    setUtente({ ...utente!, preferenze: nuove })
    setErroreScelte('')
    salvaTraPoco(nuove, (guasto) => setErroreScelte(messaggioDi(guasto)))
  }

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
  const scelte = { preferenze: leggiPreferenze(salvate), preferisci, errore: erroreScelte }
  return (
    <ContestoUtente value={{ utente, cambia: setUtente, fuori: () => setUtente(null) }}>
      <ContestoPreferenze value={scelte}>
        <Suspense fallback={<p className="risveglio">Opening…</p>}>
          <Routes>
            <Route path="/friends" element={<Amici />} />
            <Route path="/groups" element={<Gruppi />} />
            <Route path="/groups/:id" element={<Gruppo />} />
            <Route path="/explore" element={<Esplora />} />
            <Route path="/stats" element={<Statistiche />} />
            <Route path="/shop" element={<Negozio />} />
            <Route path="/fish" element={<Pesca />} />
            <Route path="/notes" element={<Appunti />} />
            <Route path="/notes/:id" element={<DocumentoAperto key={pathname} />} />
            <Route path="/room" element={<ApriStanza />} />
            <Route path="/room/:codice" element={<PaginaStanza key={pathname} />} />
            <Route path="/profile" element={<Profilo />} />
            <Route path="/profile/:id" element={<Profilo />} />
            <Route path="*" element={<Navigate to={partenza} replace />} />
          </Routes>
        </Suspense>
        <ChiamateInArrivo suAccetta={(codice) => entra(codice, { inVoce: true })} />
        {/* chi entra dal collegamento a una stanza va dai suoi amici: il tour lo vede dopo */}
        {utente.preferenze.tour !== true && !pathname.startsWith('/room') && <Tour />}
        <Fotografo />
      </ContestoPreferenze>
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

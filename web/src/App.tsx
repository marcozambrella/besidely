// Il punto di partenza del sito: sveglia il server, guarda se la persona è già entrata e sceglie la schermata.
import { lazy, Suspense, useEffect, useLayoutEffect, useState } from 'react'
import { BrowserRouter, Navigate, Route, Routes, useLocation } from 'react-router'
import { ACCESSO_SCADUTO, ErroreServer, haAccesso, leggiUtente, svegliaServer } from './api.ts'
import type { Utente } from './api.ts'
import { Entra, Iscriviti } from './Accesso.tsx'
import Amici from './Amici.tsx'
import AulaAperta from './AulaAperta.tsx'
import { useGuardaRichieste } from './richieste.ts'
import Aule from './Aule.tsx'
import Casa from './Casa.tsx'
import { ChiamateInArrivo } from './ChiamateInArrivo.tsx'
import { Filtri } from './Filtri.tsx'
import Gruppi from './Gruppi.tsx'
import Gruppo from './Gruppo.tsx'
import Negozio from './Negozio.tsx'
import { Palazzo } from './Palazzo.tsx'
import Pesca from './Pesca.tsx'
import Privacy from './Privacy.tsx'
import Profilo from './Profilo.tsx'
import Statistiche from './Statistiche.tsx'
import VestiSid from './VestiSid.tsx'
import { Attesa, Riparo } from './Pezzi.tsx'
import { Fotografo } from './Ritratto.tsx'
import { PalcoDeiVivi } from './RitrattoVivo.tsx'
import Tour from './Tour.tsx'
import { ContestoUtente } from './contesto.ts'
import { PrimaDiUscire } from './PrimaDiUscire.tsx'
import { applicaPreferenze, ContestoPreferenze, leggiPreferenze, salvaTraPoco } from './preferenze.ts'
import type { Preferenze } from './preferenze.ts'
import { CASA } from './ritorno.ts'
import { useStrada } from './strada.ts'
import { messaggioDi } from './testi.ts'

const Demo = lazy(() => import('./Demo.tsx'))
// la stanza porta con sé LiveKit e il 3D: si scarica solo quando serve
const PaginaStanza = lazy(() => import('./PaginaStanza.tsx'))
// questa porta con sé il lettore di PDF
const DocumentoAperto = lazy(() => import('./DocumentoAperto.tsx'))

const NIENTE = {} // le preferenze di chi non è ancora entrato

// chi apre il collegamento a una stanza senza essere entrato ci arriva dopo l'iscrizione. Intanto il codice resta
// nell'indirizzo, /join?room=OTTER-4821: così l'invito non si perde ricaricando la pagina
const STANZA = '/room/'
const APERTA = window.location.pathname
const INVITO = new URLSearchParams(window.location.search).get('room') ?? ''
let partenza = CASA
if (APERTA.startsWith(STANZA)) {
  partenza = APERTA
} else if (['/join', '/login'].includes(APERTA) && /^[A-Z]+-[0-9]{4}$/i.test(INVITO)) {
  partenza = STANZA + INVITO // solo un codice di stanza, mai un indirizzo scelto da altri
}

export default function App() {
  return (
    <BrowserRouter>
      <DaCapo />
      <Filtri />
      <Palazzo />
      <Riparo invece={<NonArrivata />}>
        <Routes>
          {/* questi due stanno fuori da tutto il resto: non devono aspettare il server */}
          <Route
            path="/demo"
            element={
              <Suspense fallback={<InArrivo />}>
                <Demo />
              </Suspense>
            }
          />
          <Route path="/privacy" element={<Privacy />} />
          <Route path="*" element={<ConAccesso />} />
        </Routes>
      </Riparo>
    </BrowserRouter>
  )
}

/** Un pezzo del sito non si è scaricato, o una pagina si è rotta: meglio dirlo che lasciare lo schermo vuoto. */
function NonArrivata() {
  return (
    <Attesa>
      <p role="alert">This page didn't load. Check your connection and try again.</p>
      <button className="bottone sole" onClick={() => window.location.reload()}>
        Try again
      </button>
    </Attesa>
  )
}

/** Il codice di una pagina pesante che si sta scaricando. */
function InArrivo() {
  return (
    <Attesa>
      <p role="status">Opening…</p>
    </Attesa>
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
    const invitato = partenza !== CASA
    const iscrizione = invitato ? '/join?room=' + partenza.slice(STANZA.length) : '/join'
    return (
      <Routes>
        <Route path="/login" element={<Entra entra={setUtente} invitato={invitato} />} />
        <Route path="/join" element={<Iscriviti entra={setUtente} invitato={invitato} />} />
        <Route
          path="*"
          element={
            <>
              <InArrivo /> {/* cambiare indirizzo richiede un attimo, e lo schermo resterebbe vuoto */}
              <Navigate to={iscrizione} replace />
            </>
          }
        />
      </Routes>
    )
  }
  const scelte = { preferenze: leggiPreferenze(salvate), preferisci, errore: erroreScelte }
  return (
    <ContestoUtente value={{ utente, cambia: setUtente, fuori: () => setUtente(null) }}>
      <ContestoPreferenze value={scelte}>
        <Suspense fallback={<InArrivo />}>
          <Routes>
            <Route path="/" element={<Casa />} />
            <Route path="/rooms" element={<Aule />} />
            <Route path="/rooms/:id" element={<AulaAperta key={pathname} />} />
            <Route path="/friends" element={<Amici />} />
            <Route path="/groups" element={<Gruppi />} />
            <Route path="/groups/:id" element={<Gruppo />} />
            <Route path="/stats" element={<Statistiche />} />
            <Route path="/sid" element={<VestiSid />} />
            <Route path="/shop" element={<Negozio />} />
            <Route path="/fish" element={<Pesca />} />
            <Route path="/notes/:id" element={<DocumentoAperto key={pathname} />} />
            <Route path="/room/:codice" element={<PaginaStanza key={pathname} />} />
            <Route path="/profile" element={<Profilo />} />
            <Route path="/profile/:id" element={<Profilo />} />
            <Route path="*" element={<Navigate to={partenza} replace />} />
          </Routes>
        </Suspense>
        <PrimaDiUscire />
        {!pathname.startsWith('/room/') && <GuardaRichieste />}
        <ChiamateInArrivo suAccetta={(codice) => entra(codice, { inVoce: true })} />
        {/* chi entra dal collegamento a una stanza va dai suoi amici: il tour lo vede dopo. Appena iscritto è ancora su
            /join, e il tour lo porterebbe a casa */}
        {utente.preferenze.tour !== true && partenza === CASA && !pathname.startsWith('/room/') && <Tour />}
        <Fotografo />
        <PalcoDeiVivi />
      </ContestoPreferenze>
    </ContestoUtente>
  )
}

/** I numeri accanto a Friends e Groups. Nella stanza non si vedono, e il server riposa. */
function GuardaRichieste() {
  useGuardaRichieste()
  return null
}

function Risveglio({ errore, riprova }: { errore: string; riprova: () => void }) {
  return (
    <Attesa>
      {errore === '' && (
        <p role="status">Getting your room ready. The first visit can take about a minute.</p>
      )}
      {errore !== '' && (
        <>
          <p role="alert">{errore}</p>
          <button className="bottone sole" onClick={riprova}>
            Try again
          </button>
        </>
      )}
    </Attesa>
  )
}

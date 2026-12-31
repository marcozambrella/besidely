// Dentro un'aula, prima di cominciare: il luogo, la modalità, la materia. Sotto, i materiali di chi ci studia.
import { lazy, Suspense, useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { CSSProperties, UIEvent } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router'
import { creaCorso, leggiAmici, leggiAule, leggiCorsi } from './api.ts'
import type { Amico, Aula, Corso, Modalita, PersonaVicina } from './api.ts'
import { altriIn, chiCe, inFila, nomeAula } from './aule.ts'
import { Consigliere } from './Consigliere.tsx'
import { useUtente } from './contesto.ts'
import luoghi from './luoghi.json'
import { LUOGHI_PRONTI } from './luoghiPronti.ts'
import { FRASI_MODALITA, MODALITA, NOMI_MODALITA } from './modalita.ts'
import { Fiammella, Icona, Riparo, Scelta, Scena } from './Pezzi.tsx'
import { useCalma, useTranquillo } from './schermo.ts'
import { useStrada } from './strada.ts'
import { messaggioDi } from './testi.ts'
import './Aule.css'

// porta con sé il lettore di PDF: si comincia a studiare senza aspettarlo
const Appunti = lazy(() => import('./Appunti.tsx'))
const Anteprima3D = lazy(() => import('./Anteprima3D.tsx'))

const OGNI_MEZZO_MINUTO = 30_000
const ATTESA_AMICI = 1500 // se l'elenco tarda di più si comincia senza chiamare nessuno
const LUOGO_INIZIALE = 'lofi'
const LUOGO_DEI_GRUPPI = 'gaming' // finché nessuno sceglie: è lo stesso del server

const INDIETRO = (
  <Link className="chiudi" to="/rooms" replace aria-label="Back to Study Rooms">
    <Icona disegno="M15 5l-7 7 7 7" />
  </Link>
)

export default function AulaAperta() {
  const { id } = useParams()
  const { utente } = useUtente()
  const [aula, setAula] = useState<Aula | null | undefined>(undefined) // undefined = la sto cercando
  const [errore, setErrore] = useState('')

  const carica = useCallback(async () => {
    try {
      const aule = await leggiAule()
      setAula(aule.find((altra) => (altra.id ?? 'me') === id) ?? null)
      setErrore('')
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }, [id])

  useEffect(() => {
    const primo = setTimeout(carica, 0)
    const giro = setInterval(carica, OGNI_MEZZO_MINUTO)
    return () => {
      clearTimeout(primo)
      clearInterval(giro)
    }
  }, [carica])

  let titolo = 'Study Room'
  if (aula) {
    titolo = nomeAula(aula, utente.id)
  }
  return (
    <Scena luogo="aula" titolo={titolo} prima={INDIETRO}>
      {errore !== '' && (
        <p className="errore avviso" role="alert">
          {errore}
        </p>
      )}
      {aula === undefined && errore === '' && <p className="nascosto">Opening the room</p>}
      {aula === null && (
        <p className="errore avviso" role="alert">
          This room is gone. That happens when a friendship or a group ends. Your PDFs are in{' '}
          <Link to="/rooms/me">your own room</Link>.
        </p>
      )}
      {aula && (
        <>
          <Avvio aula={aula} />
          <Suspense fallback={<ul className="mensola" />}>
            <Appunti aula={aula} />
          </Suspense>
        </>
      )}
    </Scena>
  )
}

// ---------- Come si comincia ----------

function luogoDi(aula: Aula): string {
  if (aula.luogo !== '') {
    return aula.luogo
  }
  return aula.tipo === 'gruppo' ? LUOGO_DEI_GRUPPI : LUOGO_INIZIALE
}

function Avvio({ aula }: { aula: Aula }) {
  const { utente } = useUtente()
  const { apri, entra } = useStrada()
  const vai = useNavigate()
  const { pathname, state } = useLocation()
  // dalle finestre dei luoghi si arriva con una proposta: si salva solo aprendo la stanza. Se c'è già dentro qualcuno,
  // anche io da un'altra scheda, il luogo non cambia più
  const proposto = aula.dentro.length === 0 ? state?.luogo : undefined
  const [luogo, setLuogo] = useState<string>(proposto ?? luogoDi(aula))
  const [modalita, setModalita] = useState<Modalita>('libera')
  const [amici, setAmici] = useState<Amico[] | null>(null) // null finché non arrivano, o finché non si fa senza
  const [corsi, setCorsi] = useState<Corso[]>([])
  const [corso, setCorso] = useState('') // vuoto = nessuna materia
  const [nuova, setNuova] = useState('') // la materia scritta a mano
  const [invio, setInvio] = useState(false)
  const [errore, setErrore] = useState('')

  useEffect(() => {
    // dall'ultima aggiunta. Se non arrivano si può scriverla a mano, o cominciare senza
    leggiCorsi()
      .then((elenco) => setCorsi(elenco.reverse()))
      .catch(() => {})
    // vale quello che arriva prima: poi il tasto è in vista, e la sua scritta non deve cambiare
    const senza = setTimeout(() => setAmici((attuali) => attuali ?? []), ATTESA_AMICI)
    leggiAmici()
      .then((elenco) => setAmici((attuali) => attuali ?? elenco))
      .catch(() => setAmici((attuali) => attuali ?? []))
    return () => clearTimeout(senza)
  }, [])

  const altri = altriIn(aula, utente.id)
  // squilla solo agli amici, o a chi è nel gruppo: chi è entrato una volta con un codice può non essere un amico
  const daChiamare: PersonaVicina[] = []
  for (const persona of altri) {
    const amica = amici !== null && amici.some((amico) => amico.id === persona.id)
    if (aula.tipo === 'gruppo' || amica) {
      daChiamare.push(persona)
    }
  }
  const dentro = chiCe(aula, utente.id)
  // il tasto dice chi chiama: prima di saperlo non si vede
  const pronto = dentro !== '' || aula.tipo === 'gruppo' || altri.length === 0 || amici !== null

  /** L'id della materia scelta. Quella scritta a mano si crea, se non c'è già. */
  async function materia(): Promise<string | undefined> {
    if (corso !== 'nuova') {
      return corso === '' ? undefined : corso
    }
    const nome = nuova.trim()
    const uguale = corsi.find((altro) => altro.nome.toLowerCase() === nome.toLowerCase())
    if (uguale !== undefined) {
      return uguale.id
    }
    const creata = await creaCorso({ nome, materia: nome, tipo: 'regular' })
    return creata.id
  }

  async function comincia() {
    setInvio(true)
    setErrore('')
    try {
      const idCorso = await materia()
      if (dentro !== '') {
        entra(aula.codice_stanza!, { inVoce: true, idCorso })
        return
      }
      const nomi = aula.persone.map((persona) => persona.soprannome)
      const nome = aula.tipo === 'gruppo' ? aula.nome : inFila(nomi).slice(0, 60)
      const chiama = daChiamare.map((persona) => persona.id)
      // la proposta è servita: tornando indietro si deve vedere il luogo in cui si è studiato
      vai(pathname, { replace: true, state: null })
      await apri({ id_aula: aula.id, nome, modalita, luogo, id_corso: idCorso }, chiama)
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
      setInvio(false)
    }
  }

  let bottone = 'Start studying'
  if (dentro !== '') {
    bottone = 'Go in'
  } else if (daChiamare.length > 1 && daChiamare.length === altri.length) {
    bottone = 'Start and call everyone'
  } else if (daChiamare.length > 0) {
    bottone = 'Start and call ' + inFila(daChiamare.map((persona) => persona.soprannome))
  }

  const voci = corsi.map((altro) => ({ valore: altro.id, testo: altro.nome }))
  voci.push({ valore: 'nuova', testo: 'Something else' }, { valore: '', testo: 'Just studying' })

  return (
    <section className="avvio" aria-label="Start a session">
      <div className="veduta" data-luogo={luogo}>
        <Luoghi aula={aula} luogo={luogo} fisso={aula.tipo === 'gruppo' || dentro !== ''} cambia={setLuogo} />
        {dentro === '' && <Arnesi luogo={luogo} modalita={modalita} cambia={setModalita} />}
      </div>
      <form
        className="cartellino inizio"
        onSubmit={(evento) => {
          evento.preventDefault()
          comincia()
        }}
      >
        <div>
          <h2>{dentro === '' ? NOMI_MODALITA[modalita] : dentro}</h2>
          <p aria-live="polite">
            {dentro === '' ? FRASI_MODALITA[modalita] : 'Your chair is free. Go in and pick up from there.'}
          </p>
        </div>
        <Scelta
          titolo="What are you studying?"
          nome="materia-di-oggi"
          voci={voci}
          scelto={corso}
          cambia={setCorso}
        />
        {corso === 'nuova' && (
          <label className="campo">
            <span>Subject</span>
            <input
              required
              autoFocus
              maxLength={40}
              placeholder="Biology"
              value={nuova}
              onChange={(evento) => setNuova(evento.target.value)}
            />
          </label>
        )}
        {errore !== '' && (
          <p className="errore" role="alert">
            {errore}
          </p>
        )}
        <div className="comincia">
          <button className={pronto ? 'bottone' : 'bottone attende'} disabled={invio || !pronto}>
            {bottone}
          </button>
        </div>
        <Oggetti aula={aula} />
      </form>
      {dentro === '' && <Consigliere scegli={setModalita} />}
    </section>
  )
}

/** La streak e gli oggetti di quest'aula, in una riga. */
function Oggetti({ aula }: { aula: Aula }) {
  const { oggetti, oggetti_totali } = aula.stanza_mese
  return (
    <p className="fila di-questa-aula">
      {aula.streak !== null && aula.streak > 0 && <Fiammella streak={aula.streak} />}
      <span>
        Study days add things to this room: {oggetti.length} of {oggetti_totali} this month
      </span>
    </p>
  )
}

// ---------- Il luogo ----------

/** L'immagine del luogo e, appena si può, la stanza vera: io, chi è già dentro e gli oggetti di questo mese. */
function Veduta({ luogo, aula }: { luogo: string; aula: Aula }) {
  const { utente } = useUtente()
  const calma = useCalma()
  const tranquillo = useTranquillo()
  const [pronta, setPronta] = useState(false)

  const persone = []
  for (const persona of aula.persone) {
    const qui = persona.id === utente.id || aula.dentro.includes(persona.id)
    persone.push(qui ? { chi: persona.id, avatar: persona.avatar } : null)
  }
  return (
    <>
      <img src={'/luoghi/' + luogo + '.webp'} alt="" loading="lazy" />
      {LUOGHI_PRONTI.includes(luogo) && tranquillo && !calma && (
        <div className={pronta ? 'dal-vivo pronta' : 'dal-vivo'} aria-hidden="true">
          <Riparo>
            <Suspense fallback={null}>
              <Anteprima3D
                luogo={luogo}
                persone={persone}
                oggetti={aula.stanza_mese.oggetti}
                suPronta={() => setPronta(true)}
              />
            </Suspense>
          </Riparo>
        </div>
      )}
    </>
  )
}

/** I sette luoghi in fila: si scorrono con il dito o con le frecce. Un gruppo ne ha uno solo, scelto insieme. */
function Luoghi(props: { aula: Aula; luogo: string; fisso: boolean; cambia: (luogo: string) => void }) {
  const { aula, luogo, fisso, cambia } = props
  const nastro = useRef<HTMLUListElement>(null)
  const quale = luoghi.findIndex((altro) => altro.id === luogo)
  const [primo] = useState(quale)

  // si apre già ferma sul luogo giusto: scorrendo fin lì si vedrebbero passare, e caricare, tutti gli altri
  useLayoutEffect(() => {
    if (nastro.current !== null) {
      nastro.current.scrollTo({ left: primo * nastro.current.clientWidth, behavior: 'instant' })
    }
  }, [primo])

  function vaiA(numero: number) {
    nastro.current!.scrollTo({ left: numero * nastro.current!.clientWidth })
  }

  function scorso(evento: UIEvent<HTMLUListElement>) {
    const { scrollLeft, clientWidth } = evento.currentTarget
    const numero = Math.round(scrollLeft / clientWidth)
    cambia(luoghi[numero].id)
  }

  if (fisso) {
    return (
      <div className="luoghi">
        <Veduta luogo={luogo} aula={aula} />
        <p className="nome-luogo">{luoghi[quale].nome}</p>
      </div>
    )
  }
  return (
    <div className="luoghi">
      <ul ref={nastro} onScroll={scorso} aria-hidden="true">
        {luoghi.map((altro) => (
          <li key={altro.id}>
            {altro.id === luogo && <Veduta luogo={luogo} aula={aula} />}
            {altro.id !== luogo && <img src={'/luoghi/' + altro.id + '.webp'} alt="" loading="lazy" />}
          </li>
        ))}
      </ul>
      <div className="nome-luogo">
        <button
          type="button"
          aria-label="Previous place"
          disabled={quale === 0}
          onClick={() => vaiA(quale - 1)}
        >
          <Icona disegno="M15 5l-7 7 7 7" />
        </button>
        <p aria-live="polite">{luoghi[quale].nome}</p>
        <button
          type="button"
          aria-label="Next place"
          disabled={quale === luoghi.length - 1}
          onClick={() => vaiA(quale + 1)}
        >
          <Icona disegno="M9 5l7 7-7 7" />
        </button>
      </div>
    </div>
  )
}

// ---------- La modalità ----------

/** Ogni luogo ha i suoi oggetti per scegliere: cartucce, vinili, libri, templi. */
function Arnesi(props: { luogo: string; modalita: Modalita; cambia: (modalita: Modalita) => void }) {
  const { luogo, modalita, cambia } = props
  const fila = useRef<HTMLFieldSetElement>(null)

  // sul telefono sono in una riga che scorre: quella scelta va in mezzo, anche quando la sceglie il consigliere
  useEffect(() => {
    const scelta = fila.current!.querySelector<HTMLElement>('label:has(:checked)')!
    fila.current!.scrollLeft = scelta.offsetLeft - (fila.current!.clientWidth - scelta.offsetWidth) / 2
  }, [modalita])

  return (
    <fieldset className="arnesi" ref={fila}>
      <legend>How do you want to study?</legend>
      {MODALITA.map((altra, numero) => (
        <label key={altra} style={{ '--numero': numero } as CSSProperties}>
          <input
            type="radio"
            name="modalita"
            value={altra}
            checked={modalita === altra}
            onChange={() => cambia(altra)}
          />
          <img src={'/modalita/' + luogo + '-' + altra + '.webp'} width="312" height="299" alt="" />
          <span>{NOMI_MODALITA[altra]}</span>
        </label>
      ))}
    </fieldset>
  )
}

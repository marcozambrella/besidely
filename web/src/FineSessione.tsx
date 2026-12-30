// La pagina di fine sessione: chi ha studiato festeggia nel suo luogo, e accanto c'è quello che ha avuto davvero.
import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { Link } from 'react-router'
import type { Gesto } from './animazioni.ts'
import { leggiAule, leggiProgressi, leggiUtente } from './api.ts'
import type { Aula, EsitoSessione, PersonaStanza, Progressi, VestitiSid } from './api.ts'
import { useUtente } from './contesto.ts'
import { nomiOggetti } from './oggetti.ts'
import { Fiamma, Fiammella, Icona, Panorama, Riparo, VaiACasa } from './Pezzi.tsx'
import { PremioNuovo } from './PremioNuovo.tsx'
import { Ritratto } from './Ritratto.tsx'
import type { InClasse } from './Scene3D.tsx'
import { premiNuovi, sidDi } from './sid.ts'
import type { Premio } from './sid.ts'
import type { Uscita } from './Stanza.tsx'
import './FineSessione.css'

const Classe = lazy(() => import('./Scene3D.tsx').then((modulo) => ({ default: modulo.Classe })))

const FESTA = 6000 // millisecondi
const MINUTI_GIORNATA = 10 // da quanti minuti un giorno conta: lo decide server/numeri.py

// Dove sta ognuno, in metri dal centro. Io sono il primo; chi non ci sta davanti sale sul gradino, tra due teste
interface Posto {
  x: number
  dietro: boolean
}
const DAVANTI: Record<number, number[]> = {
  1: [0],
  2: [-0.6, 0.6],
  3: [0, -1.15, 1.15],
  4: [-0.55, 0.55, -1.65, 1.65],
  5: [0, -1.15, 1.15],
  6: [-0.55, 0.55, -1.65, 1.65],
}
const DIETRO: Record<number, number[]> = { 5: [-0.6, 0.6], 6: [-1.1, 1.1] }
const MASSIMO = 6 // quante persone può avere una stanza
const POSTO_DI_SID = 1.2 // metri, a destra di tutti: gli altri si spostano di metà

function postiPer(quanti: number): Posto[] {
  const posti = []
  for (const x of DAVANTI[quanti]) {
    posti.push({ x: x - POSTO_DI_SID / 2, dietro: false })
  }
  for (const x of DIETRO[quanti] ?? []) {
    posti.push({ x: x - POSTO_DI_SID / 2, dietro: true })
  }
  return posti
}

/** Prima io, poi chi era con me. */
function ioDavanti(persone: PersonaStanza[], io: string): PersonaStanza[] {
  const me = persone.filter((persona) => persona.id === io)
  const altri = persone.filter((persona) => persona.id !== io)
  return [...me, ...altri].slice(0, MASSIMO)
}

export function FineSessione({ uscita, chiudi }: { uscita: Uscita; chiudi: () => void }) {
  const { esito, luogo, idAula } = uscita
  const { utente, cambia } = useUtente()
  const titolo = useRef<HTMLHeadingElement>(null)
  const [progressi, setProgressi] = useState<Progressi | null>(null)
  const [aula, setAula] = useState<Aula | undefined>(undefined)
  const [premi, setPremi] = useState<Premio[]>([])
  const persone = ioDavanti(uscita.persone, utente.id)
  const saluto = esito.minuti === 0 ? 'See you soon, ' : 'Nice work, '

  useEffect(() => {
    document.title = 'Session over · Besidely'
    titolo.current!.focus({ preventScroll: true }) // chi ascolta la pagina comincia da qui
  }, [])

  // Senza rete restano minuti e monete, che si sanno già: le altre righe non compaiono
  useEffect(() => {
    leggiProgressi()
      .then((nuovi) => {
        setProgressi(nuovi)
        setPremi(premiNuovi(nuovi.premi_nuovi))
      })
      .catch(() => {})
    leggiAule()
      .then((aule) => setAula(aule.find((una) => una.id === idAula)))
      .catch(() => {})
    leggiUtente()
      .then(cambia) // le monete nuove servono anche al negozio
      .catch(() => {})
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  return (
    <div className="scena palco fine-sessione" data-luogo={luogo}>
      <Panorama luogo={luogo} />
      <header className="testata">
        <div className="insegna">
          <VaiACasa />
          <h1 ref={titolo} tabIndex={-1}>
            {saluto + utente.soprannome + '!'}
          </h1>
        </div>
      </header>
      <FotoDiGruppo
        persone={persone}
        io={utente.id}
        festeggiano={esito.minuti > 0}
        progressi={progressi}
        vestiti={utente.sid}
      />
      <main className="cartellino">
        {esito.minuti === 0 && (
          <p>
            You were here for less than a minute, so there is nothing to add up yet. The room is always open.
          </p>
        )}
        {esito.minuti > 0 && (
          <ul className="avuti">
            <Minuti esito={esito} progressi={progressi} />
            {esito.monete > 0 && <Guadagnate esito={esito} />}
            {progressi !== null && <Giorno progressi={progressi} />}
            {aula !== undefined && <DellAula aula={aula} />}
            {progressi !== null && <ConGliAmici progressi={progressi} persone={persone} />}
          </ul>
        )}
        {premi.length > 0 && (
          <PremioNuovo premi={premi} messo={() => setPremi([])} chiudi={() => setPremi([])} />
        )}
        <div className="fila">
          {esito.pescata_gratis && (
            <Link className="bottone sole" to="/fish">
              You earned a free cast
            </Link>
          )}
          <button className="bottone" onClick={chiudi}>
            Done
          </button>
        </div>
      </main>
    </div>
  )
}

// ---------- I personaggi ----------

function FotoDiGruppo(props: {
  persone: PersonaStanza[]
  io: string
  festeggiano: boolean
  progressi: Progressi | null
  vestiti: VestitiSid // quelli di Sid
}) {
  const [appenaArrivati, setAppenaArrivati] = useState(true)
  const posti = postiPer(props.persone.length)
  const inPiedi: InClasse[] = []
  let largo = 1.3 // il posto di una persona sola con le braccia alzate
  let alto = 2.4
  for (const [numero, persona] of props.persone.entries()) {
    const posto = posti[numero]
    const chi: InClasse = { ...posto, nome: persona.id, avatar: persona.avatar }
    if (appenaArrivati) {
      chi.gesto = props.festeggiano ? 'festeggia' : 'saluta'
    }
    inPiedi.push(chi)
    largo = Math.max(largo, Math.abs(posto.x + POSTO_DI_SID / 2) * 2 + 1.3)
    if (posto.dietro) {
      alto = 3.2 // sopra le teste di dietro ci sta anche il nome
    }
  }

  let sid
  if (props.progressi !== null) {
    const { mascotte, studiato_oggi } = props.progressi
    let gesto: Gesto | null = null
    if (appenaArrivati) {
      gesto = studiato_oggi ? 'festeggia' : 'saluta'
    }
    sid = { ...sidDi(mascotte, props.vestiti), x: largo / 2, gesto }
  }
  largo += POSTO_DI_SID

  useEffect(() => {
    const fine = setTimeout(() => setAppenaArrivati(false), FESTA)
    return () => clearTimeout(fine)
  }, [])

  const misure = { '--largo': largo, '--alto': alto } as React.CSSProperties
  return (
    <div className="personaggi" style={misure}>
      <Riparo invece={<Ritratti persone={props.persone} />}>
        <Suspense fallback={null}>
          <Classe persone={inPiedi} largo={largo} alto={alto} sid={sid} />
        </Suspense>
      </Riparo>
      {props.persone.length > 1 &&
        props.persone.map((persona, numero) => (
          <span
            key={persona.id}
            className={posti[numero].dietro ? 'chi dietro' : 'chi'}
            style={{ '--x': posti[numero].x } as React.CSSProperties}
          >
            {persona.id === props.io ? 'You' : persona.soprannome}
          </span>
        ))}
    </div>
  )
}

/** Se il 3D non c'è: le foto, o le iniziali, ognuna sopra il suo nome. */
function Ritratti({ persone }: { persone: PersonaStanza[] }) {
  const posti = postiPer(persone.length)
  return persone.map((persona, numero) => (
    <span
      key={persona.id}
      className={posti[numero].dietro ? 'foto dietro' : 'foto'}
      style={{ '--x': posti[numero].x } as React.CSSProperties}
    >
      <Ritratto soggetto={{ avatar: persona.avatar }} nome={persona.soprannome} />
    </span>
  ))
}

// ---------- Quello che ha avuto, una riga per cosa ----------

/** La figura non si legge ad alta voce: quello che dice lo dicono già le parole. */
function Avuto(props: { figura: ReactNode; cosa: string; dettaglio?: string }) {
  return (
    <li>
      <span className="figura" aria-hidden="true">
        {props.figura}
      </span>
      <span>
        <strong>{props.cosa}</strong>
        {props.dettaglio !== undefined && <small>{props.dettaglio}</small>}
      </span>
    </li>
  )
}

function quanti(numero: number, uno: string, tanti: string): string {
  return numero + ' ' + (numero === 1 ? uno : tanti)
}

function Minuti({ esito, progressi }: { esito: EsitoSessione; progressi: Progressi | null }) {
  let dettaglio
  if (progressi !== null && progressi.minuti_oggi > esito.minuti) {
    dettaglio = progressi.minuti_oggi + ' minutes in all today'
  }
  return (
    <Avuto
      figura={<Icona disegno="M12 3a9 9 0 1 0 0 18a9 9 0 0 0 0-18M12 7.5V12l3 2" />}
      cosa={quanti(esito.minuti, 'minute', 'minutes') + ' of studying'}
      dettaglio={dettaglio}
    />
  )
}

function Guadagnate({ esito }: { esito: EsitoSessione }) {
  const { gruppo } = esito.dettaglio_monete
  let dettaglio
  if (gruppo > 0) {
    dettaglio = gruppo + ' of them for studying together'
  }
  return (
    <Avuto
      figura={<span className="monete" />}
      cosa={'+' + quanti(esito.monete, 'coin', 'coins')}
      dettaglio={dettaglio}
    />
  )
}

function Giorno({ progressi }: { progressi: Progressi }) {
  const { studiato_oggi, streak, settimana, minuti_oggi } = progressi
  if (studiato_oggi) {
    const questa = settimana.fatti + ' of ' + settimana.obiettivo + ' days this week'
    return (
      <Avuto
        figura={<Fiamma streak={streak} settimana={settimana} />}
        cosa="Today counts"
        dettaglio={streak + ' day streak, ' + questa}
      />
    )
  }
  const mancano = Math.max(1, MINUTI_GIORNATA - minuti_oggi)
  return (
    <Avuto
      figura={<Fiamma streak={streak} settimana={settimana} />}
      cosa={quanti(mancano, 'more minute', 'more minutes') + ' and today counts'}
      dettaglio="Any time today, in any room. What you did is saved."
    />
  )
}

/** L'oggetto di oggi della stanza, e la streak se è la stanza di un gruppo. */
function DellAula({ aula }: { aula: Aula }) {
  const { oggetto_di_oggi: oggetto, oggetti, oggetti_totali } = aula.stanza_mese
  return (
    <>
      {oggetto !== null && (
        <Avuto
          figura={<img src={'/oggetti/' + oggetto + '.webp'} alt="" />}
          cosa={'New in the room: ' + nomiOggetti([oggetto])}
          dettaglio={oggetti.length + ' of ' + oggetti_totali + ' this month'}
        />
      )}
      {aula.tipo === 'gruppo' && aula.fatta_oggi === true && (
        <Avuto
          figura={<Fiammella streak={aula.streak!} />}
          cosa={aula.nome}
          dettaglio={aula.streak + ' day group streak'}
        />
      )}
    </>
  )
}

/** Le fiamme cresciute oggi con chi era nella stanza: una riga sola, se no in sei l'elenco non finisce più. */
function ConGliAmici({ progressi, persone }: { progressi: Progressi; persone: PersonaStanza[] }) {
  const cerano = persone.map((persona) => persona.id)
  const cresciute = progressi.streak_amici.filter((amico) => amico.fatta_oggi && cerano.includes(amico.id))
  if (cresciute.length === 0) {
    return null
  }
  const primo = cresciute[0]
  if (cresciute.length === 1) {
    return (
      <Avuto
        figura={<Fiamma streak={primo.streak} settimana={primo.settimana} />}
        cosa={'You and ' + primo.soprannome}
        dettaglio={primo.streak + ' day streak together'}
      />
    )
  }
  const giorni = cresciute.map((amico) => amico.soprannome + ' ' + quanti(amico.streak, 'day', 'days'))
  return (
    <Avuto
      figura={<Fiammella streak={primo.streak} />}
      cosa={cresciute.length + ' flames with friends grew'}
      dettaglio={giorni.join(', ')}
    />
  )
}

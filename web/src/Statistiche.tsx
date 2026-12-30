// Le statistiche: ogni giorno è una pila sull'asse, un libro ogni quarto d'ora studiato, del colore della materia.
// Quattro libri della stessa materia diventano una cassa da un'ora: così la pila non diventa una torre.
// Sotto, le ultime cinque settimane, materie e modalità, le streak e gli oggetti della stanza personale.
import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { leggiGruppi, leggiProfilo, leggiProgressi } from './api.ts'
import type { Gruppo, MinutiMateria, Profilo, Progressi } from './api.ts'
import { Fiamma, Icona, Scena } from './Pezzi.tsx'
import { NOMI_MODALITA } from './modalita.ts'
import { Ritratto } from './Ritratto.tsx'
import { StanzaMese } from './StanzaMese.tsx'
import { useUtente } from './contesto.ts'
import { sidDi } from './sid.ts'
import { messaggioDi } from './testi.ts'
import { SENZA_CORSO, vociMaterie } from './materie.ts'
import type { Voce } from './materie.ts'
import { durata, SETTIMANE, settimane } from './settimane.ts'
import type { Giorno, SettimanaStudio } from './settimane.ts'
import './Statistiche.css'

const MINUTI_LIBRO = 15
const MINUTI_CASSA = 60
const COLONNA = 300 // con le casse c'è sempre posto per cinque ore, così restano basse e larghe

interface Dati {
  progressi: Progressi
  profilo: Profilo
  gruppi: Gruppo[]
}

export default function Statistiche() {
  const { utente } = useUtente()
  const [dati, setDati] = useState<Dati | null>(null)
  const [scelta, setScelta] = useState(0) // 0 = questa settimana, 1 = quella prima
  const [errore, setErrore] = useState('')

  useEffect(() => {
    async function carica() {
      try {
        const [progressi, profilo, gruppi] = await Promise.all([
          leggiProgressi(),
          leggiProfilo(utente.id),
          leggiGruppi(),
        ])
        setDati({ progressi, profilo, gruppi })
      } catch (guasto) {
        setErrore(messaggioDi(guasto))
      }
    }
    carica()
  }, [utente.id])

  const tutte = settimane(dati === null ? [] : dati.progressi.calendario, utente.fuso)
  const settimana = tutte[scelta]

  return (
    <Scena
      luogo="profile"
      titolo="Stats"
      classe="statistiche"
      prima={
        <Link className="chiudi" to="/profile" replace aria-label="Back to Profile">
          <Icona disegno="M15 5l-7 7 7 7" />
        </Link>
      }
      accanto={
        <div className="sceglie-settimana">
          <button
            aria-label="Week before"
            disabled={scelta === SETTIMANE - 1}
            onClick={() => setScelta(scelta + 1)}
          >
            <Icona disegno="M15 5l-7 7 7 7" />
          </button>
          <h2 aria-live="polite">
            <small>{settimana.nome}</small>
            {durata(settimana.minuti)}
          </h2>
          <button aria-label="Week after" disabled={scelta === 0} onClick={() => setScelta(scelta - 1)}>
            <Icona disegno="M9 5l7 7-7 7" />
          </button>
        </div>
      }
    >
      {errore !== '' && (
        <p className="errore avviso" role="alert">
          {errore}
        </p>
      )}
      {dati !== null && (
        <>
          <Pile
            giorni={settimana.giorni}
            tutte={tutte}
            materie={dati.progressi.per_materia}
            obiettivo={dati.progressi.obiettivo_minuti}
          />
          <main className="schede">
            <CinqueSettimane tutte={tutte} ore={dati.profilo.ore} />
            <Divisi progressi={dati.progressi} />
            <Streak {...dati} />
            <div className="cartellino">
              <StanzaMese
                titolo="Your own room"
                stanza={dati.progressi.stanza_mese}
                come="A new thing shows up each day you study in it."
              />
            </div>
          </main>
        </>
      )}
    </Scena>
  )
}

// ---------- I giorni ----------

function Pile(props: {
  giorni: Giorno[]
  tutte: SettimanaStudio[]
  materie: MinutiMateria[]
  obiettivo: number
}) {
  // la scala è la stessa per tutte le settimane: cambiando settimana le pile si possono confrontare
  let massimo = props.obiettivo
  let casse = false
  for (const settimana of props.tutte) {
    for (const giorno of settimana.giorni) {
      massimo = Math.max(massimo, giorno.minuti)
      casse = casse || giorno.materie.some(({ minuti }) => minuti >= MINUTI_CASSA)
    }
  }
  if (casse) {
    massimo = Math.max(massimo, COLONNA)
  }
  const voci = vociMaterie(props.materie)
  const conMaterie = props.materie.some(({ materia }) => materia !== null)
  const vuoto = props.tutte.every((settimana) => settimana.minuti === 0)
  const corti = props.giorni.some((giorno) => giorno.minuti > 0 && !giorno.vale)
  const misure = { '--massimo': massimo, '--obiettivo': props.obiettivo } as React.CSSProperties
  return (
    <section className={conMaterie ? 'giorni con-materie' : 'giorni'} style={misure}>
      <ol>
        {props.giorni.map((giorno) => (
          <li className={giorno.oggi ? 'oggi' : ''} title={elencoMaterie(giorno)} key={giorno.data}>
            <Pila giorno={giorno} voci={voci} />
            <div className="etichetta">
              <span className="nascosto">{giorno.intero}</span>
              <strong aria-hidden="true">{giorno.oggi ? 'Today' : giorno.breve}</strong>
              <span>{giorno.futuro ? '–' : durata(giorno.minuti)}</span>
              {giorno.minuti > 0 && !giorno.vale && <span className="nascosto">, too short to count</span>}
              {giorno.minuti > 0 && <span className="nascosto">: {elencoMaterie(giorno)}</span>}
            </div>
          </li>
        ))}
      </ol>
      {vuoto && (
        <div className="cartellino primo">
          <p>Your first book lands here after {MINUTI_LIBRO} minutes of studying.</p>
          <Link className="bottone sole" to="/rooms/me">
            Open a room
          </Link>
        </div>
      )}
      {conMaterie && (
        <ul className="legenda" aria-label="Subjects">
          {voci.map((voce) => (
            <li key={voce.classe}>
              <span className={'libro ' + voce.classe} /> {voce.nome}
            </li>
          ))}
        </ul>
      )}
      <ul className="legenda misure">
        <li>
          <span className="libro" /> One book is {MINUTI_LIBRO} minutes
        </li>
        {casse && (
          <li>
            <span className="libro baule" /> One crate is 1 hour
          </li>
        )}
        <li>
          <span className="traguardo" /> Your daily goal, {durata(props.obiettivo)}
        </li>
        {corti && (
          <li className="corta">
            <span className="libro" /> Too short to count for your streak
          </li>
        )}
      </ul>
    </section>
  )
}

/** "Biology 45 min, Math 20 min": per chi passa col mouse e per chi usa un lettore di schermo. */
function elencoMaterie(giorno: Giorno): string {
  const pezzi = []
  for (const { materia, minuti } of giorno.materie) {
    pezzi.push((materia ?? SENZA_CORSO) + ' ' + durata(minuti))
  }
  return pezzi.join(', ')
}

/** L'altezza è esatta: l'ultimo libro di ogni materia è sottile quanto i minuti che restano. */
function Pila({ giorno, voci }: { giorno: Giorno; voci: Voce[] }) {
  const pezzi: { classe: string; minuti: number }[] = []
  for (const voce of voci) {
    let restano = 0
    for (const { materia, minuti } of giorno.materie) {
      if (voce.materie.includes(materia)) {
        restano += minuti
      }
    }
    while (restano >= MINUTI_CASSA) {
      pezzi.push({ classe: 'libro baule ' + voce.classe, minuti: MINUTI_CASSA })
      restano -= MINUTI_CASSA
    }
    while (restano > 0) {
      pezzi.push({ classe: 'libro ' + voce.classe, minuti: Math.min(restano, MINUTI_LIBRO) })
      restano -= MINUTI_LIBRO
    }
  }
  return (
    <div className={giorno.vale ? 'pila' : 'pila corta'} aria-hidden="true">
      {pezzi.map(({ classe, minuti }, numero) => (
        <span className={classe} style={{ '--minuti': minuti } as React.CSSProperties} key={numero} />
      ))}
    </div>
  )
}

// ---------- Le schede ----------

function CinqueSettimane({ tutte, ore }: { tutte: SettimanaStudio[]; ore: number }) {
  return (
    <section className="cartellino tempi">
      <h3>Last {SETTIMANE} weeks</h3>
      <Barre righe={tutte} />
      <p>
        {ore} {ore === 1 ? 'hour' : 'hours'} since you joined.
      </p>
    </section>
  )
}

/** Gli stessi minuti divisi in due modi. 35 giorni esatti: la scheda delle settimane parte da un lunedì. */
function Divisi({ progressi }: { progressi: Progressi }) {
  const voci = vociMaterie(progressi.per_materia)
  const materie: Riga[] = []
  for (const { materia, minuti } of progressi.per_materia) {
    const voce = voci.find((possibile) => possibile.materie.includes(materia))!
    materie.push({ nome: materia ?? SENZA_CORSO, minuti, classe: voce.classe })
  }
  const modalita: Riga[] = []
  for (const divisa of progressi.per_modalita) {
    modalita.push({ nome: NOMI_MODALITA[divisa.modalita], minuti: divisa.minuti })
  }
  return (
    <>
      {materie.length > 0 && (
        <section className="cartellino tempi">
          <h3>Subjects, last 35 days</h3>
          <Barre righe={materie} />
        </section>
      )}
      {modalita.length > 0 && (
        <section className="cartellino tempi">
          <h3>Study modes, last 35 days</h3>
          <Barre righe={modalita} />
        </section>
      )}
    </>
  )
}

interface Riga {
  nome: string
  minuti: number
  classe?: string // il colore della materia
}

function Barre({ righe }: { righe: Riga[] }) {
  let massimo = 1
  for (const riga of righe) {
    massimo = Math.max(massimo, riga.minuti)
  }
  return (
    <ul>
      {righe.map((riga) => (
        <li key={riga.nome}>
          <span>{riga.nome}</span>
          <strong>{durata(riga.minuti)}</strong>
          <span
            className={'barra ' + (riga.classe ?? '')}
            style={{ width: (riga.minuti / massimo) * 100 + '%' }}
          />
        </li>
      ))}
    </ul>
  )
}

function Streak({ progressi, gruppi }: Dati) {
  const { utente } = useUtente()
  const accesi = gruppi.filter((gruppo) => gruppo.mio_stato === 'membro' && gruppo.streak > 0)
  const { settimana } = progressi
  return (
    <section className="cartellino streak">
      <h3>Streaks</h3>
      <div className="insieme">
        <Ritratto soggetto={sidDi(progressi.mascotte, utente.sid)} nome="Sid" />
        <div>
          <Fiamma streak={progressi.streak} settimana={settimana} alta={64} />
          <p>
            Yours: {settimana.fatti} of {settimana.obiettivo} days this week
          </p>
          <p className="aiuto">
            {settimana.salva_streak} {settimana.salva_streak === 1 ? 'streak saver' : 'streak savers'} left
            this month
          </p>
        </div>
      </div>
      <ul className="elenco">
        {accesi.map((gruppo) => (
          <li key={gruppo.id}>
            <Ritratto
              soggetto={{ mascotte: gruppo.mascotte, livello: gruppo.umore_mascotte.livello }}
              nome={gruppo.nome}
            />
            <strong>{gruppo.nome}</strong>
            <Fiamma streak={gruppo.streak} settimana={gruppo.settimana} />
          </li>
        ))}
        {progressi.streak_amici.map((amico) => (
          <li key={amico.id}>
            <Ritratto soggetto={{ avatar: amico.avatar }} nome={amico.soprannome} />
            <strong>{amico.soprannome}</strong>
            <Fiamma streak={amico.streak} settimana={amico.settimana} />
          </li>
        ))}
      </ul>
      {accesi.length === 0 && progressi.streak_amici.length === 0 && (
        <p>Study with a friend for 10 minutes and you two start a streak.</p>
      )}
    </section>
  )
}

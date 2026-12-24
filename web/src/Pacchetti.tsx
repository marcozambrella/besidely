// Il banco della bottega: i pacchetti, l'etichetta con le probabilità, la tessera delle ore di studio, e l'apertura.
// Niente fretta: le offerte non scadono, le missioni nemmeno, e le probabilità si leggono sempre prima di aprire.
import { useEffect, useRef, useState } from 'react'
import {
  apriMissione,
  apriRegalo,
  cambiaUtente,
  compraPacchetto,
  leggiPacchetti,
  leggiProgressi,
  tieniUno,
} from './api.ts'
import type {
  Apertura,
  CosaUscita,
  DaScegliere,
  Missione,
  Oggetto,
  Pacchetti,
  Pacchetto,
  Progressi,
  TipoPacchetto,
} from './api.ts'
import { CartellinoRarita, Finestra, FotoOggetto, Icona, Monete } from './Pezzi.tsx'
import { haAddosso, meritaFesta, modifichePer } from './aspetto.ts'
import { useUtente } from './contesto.ts'
import { useCalma } from './schermo.ts'
import { messaggioDi, percento, RARITA } from './testi.ts'
import { Trionfo } from './Trionfo.tsx'
import './Pacchetti.css'

const NOMI: Record<TipoPacchetto, string> = {
  piccolo: 'Paper Bag',
  grande: 'Big Crate',
  raro: 'Blue Tin',
  missione: 'House Special',
  scelta: 'Take Your Pick',
}

const STELLA = 'M12 2.5l2.9 6.1 6.6.9-4.8 4.6 1.2 6.6L12 17.5l-5.9 3.2 1.2-6.6L2.5 9.5l6.6-.9z'

/** Le foto le fa modelli3d/crea_bottega.py. */
function FotoPacchetto({ tipo, aperto }: { tipo: TipoPacchetto; aperto?: boolean }) {
  const quale = aperto ? tipo + '_aperto' : tipo
  return <img src={'/negozio/bottega/' + quale + '.webp'} width="480" height="480" alt="" />
}

// ---------- Il banco ----------

type ConRegalo = Progressi & { regalo_compleanno: boolean } // via appena il campo è in api.ts

/** Quello che si guarda da vicino: un pacchetto in vendita, oppure quello di una missione. */
interface Guardato {
  pacchetto: Pacchetto
  missione: Missione | null
}

export function Banco({ dopo }: { dopo: () => void }) {
  const { utente, cambia } = useUtente()
  const [dati, setDati] = useState<Pacchetti | null>(null)
  const [regalo, setRegalo] = useState(false) // è il suo compleanno, e quello di quest'anno è ancora chiuso
  const [guardato, setGuardato] = useState<Guardato | null>(null)
  const [apertura, setApertura] = useState<Apertura | null>(null)
  const [errore, setErrore] = useState('')

  useEffect(() => {
    leggiPacchetti()
      .then(setDati)
      .catch((guasto) => setErrore(messaggioDi(guasto)))
    leggiProgressi()
      .then((progressi) => setRegalo((progressi as ConRegalo).regalo_compleanno))
      .catch(() => {}) // senza progressi manca solo il regalo, il negozio funziona
  }, [])

  async function scartaIlRegalo() {
    setErrore('')
    try {
      const { oggetto } = await apriRegalo()
      const carta: CosaUscita = {
        tipo: 'oggetto',
        rarita: oggetto.rarita,
        oggetto,
        doppione: false,
        monete: 0,
      }
      setApertura({ tipo: 'missione', pescate: [carta], da_scegliere: null, saldo: utente.monete })
      setRegalo(false)
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }

  /** Le monete e gli oggetti nuovi si vedono solo adesso: prima rovinerebbero la sorpresa. */
  async function finita(saldo: number) {
    setApertura(null)
    cambia({ ...utente, monete: saldo })
    dopo()
    try {
      setDati(await leggiPacchetti())
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }

  if (dati === null) {
    return errore === '' ? null : <Guasto messaggio={errore} />
  }
  const inVendita = dati.pacchetti.filter((uno) => uno.prezzo !== null)
  const inSospeso = dati.da_scegliere[0]

  return (
    <section className="bancone" aria-label="On the counter">
      <div className="sopra">
        <p className="insegnetta">Take your time. Nothing here runs out.</p>
        <img
          className="gatto"
          src="/negozio/bottega/gatto.webp"
          width="400"
          height="400"
          alt="The shop cat, asleep"
        />
        <ul>
          {inVendita.map((pacchetto) => (
            <li key={pacchetto.tipo}>
              <button className="pacco" onClick={() => setGuardato({ pacchetto, missione: null })}>
                <FotoPacchetto tipo={pacchetto.tipo} />
                <span className="nome">{NOMI[pacchetto.tipo]}</span>
                <span className="prezzo">
                  <Monete quante={pacchetto.prezzo!} />
                </span>
              </button>
            </li>
          ))}
        </ul>
      </div>
      <div className="fronte">
        {errore !== '' && <Guasto messaggio={errore} />}
        {regalo && (
          <button className="in-sospeso" onClick={scartaIlRegalo}>
            <FotoPacchetto tipo="missione" />
            <span>
              <strong>Happy birthday!</strong>
              This one's on the house. Tap to unwrap it.
            </span>
          </button>
        )}
        {inSospeso !== undefined && (
          <button
            className="in-sospeso"
            onClick={() =>
              setApertura({ tipo: 'scelta', pescate: [], da_scegliere: inSospeso, saldo: utente.monete })
            }
          >
            <FotoPacchetto tipo="scelta" />
            <span>
              <strong>Your pick is still here</strong>
              Three things on the tray. One is yours.
            </span>
          </button>
        )}
        <Tessera
          dati={dati}
          guarda={(missione) => {
            const pacchetto = dati.pacchetti.find((uno) => uno.tipo === missione.tipo)!
            setGuardato({ pacchetto, missione })
          }}
        />
      </div>
      {guardato !== null && (
        <DaVicino
          guardato={guardato}
          ore={dati.ore}
          chiudi={() => setGuardato(null)}
          aperto={(uscita) => {
            setGuardato(null)
            setApertura(uscita)
          }}
        />
      )}
      {apertura !== null && <Spacchetta apertura={apertura} finita={finita} />}
    </section>
  )
}

function Guasto({ messaggio }: { messaggio: string }) {
  return (
    <p className="errore" role="alert">
      {messaggio}
    </p>
  )
}

/** La tessera a timbri: ogni timbro è un pacchetto guadagnato studiando. */
function Tessera({ dati, guarda }: { dati: Pacchetti; guarda: (missione: Missione) => void }) {
  const prossima = dati.missioni.find((missione) => !missione.fatta)
  let frase = 'Every stamp is earned. Thanks for studying here.'
  if (prossima !== undefined) {
    const mancano = Math.round((prossima.ore - dati.ore) * 10) / 10
    frase = mancano.toLocaleString('en-US') + (mancano === 1 ? ' hour' : ' hours') + ' to the next stamp.'
  }
  return (
    <section className="tessera" aria-label="Study card">
      <header>
        <h2>Study card</h2>
        <p>
          <strong>{dati.ore.toLocaleString('en-US')} hours studied.</strong> {frase} Each one opens a free
          pack, and they never expire.
        </p>
      </header>
      <ol>
        {dati.missioni.map((missione) => (
          <li key={missione.ore}>
            <Timbro missione={missione} guarda={() => guarda(missione)} />
          </li>
        ))}
      </ol>
    </section>
  )
}

function Timbro({ missione, guarda }: { missione: Missione; guarda: () => void }) {
  const ore = missione.ore + ' hours'
  if (missione.aperta) {
    return (
      <span className="timbro" data-stato="aperta">
        <Icona disegno={STELLA} />
        <span>
          <span className="nascosto">{ore}, </span>Opened
        </span>
      </span>
    )
  }
  return (
    <button
      className="timbro"
      data-stato={missione.fatta ? 'pronta' : 'chiusa'}
      aria-label={ore + ': ' + NOMI[missione.tipo] + (missione.fatta ? ', ready to open' : '')}
      onClick={guarda}
    >
      {missione.fatta && <FotoPacchetto tipo={missione.tipo} />}
      {!missione.fatta && <span className="ore">{missione.ore}</span>}
      <span>{missione.fatta ? 'Open' : 'hours'}</span>
    </button>
  )
}

// ---------- Un pacchetto da vicino ----------

function DaVicino(props: {
  guardato: Guardato
  ore: number
  chiudi: () => void
  aperto: (apertura: Apertura) => void
}) {
  const { pacchetto, missione } = props.guardato
  const { utente } = useUtente()
  const [errore, setErrore] = useState('')
  const [invio, setInvio] = useState(false)
  const mancano = missione === null ? pacchetto.prezzo! - utente.monete : 0

  async function apri() {
    setInvio(true)
    setErrore('')
    try {
      if (missione === null) {
        props.aperto(await compraPacchetto(pacchetto.tipo))
      } else {
        props.aperto(await apriMissione(missione.ore))
      }
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
      setInvio(false)
    }
  }

  return (
    <Finestra titolo={NOMI[pacchetto.tipo]} chiudi={props.chiudi}>
      <div className="da-vicino">
        <FotoPacchetto tipo={pacchetto.tipo} />
        <Etichetta pacchetto={pacchetto} />
      </div>
      {errore !== '' && <Guasto messaggio={errore} />}
      {missione === null && (
        <button className="bottone sole" disabled={invio || mancano > 0} onClick={apri}>
          Buy for <Monete quante={pacchetto.prezzo!} />
        </button>
      )}
      {mancano > 0 && <p className="aiuto">{mancano.toLocaleString('en-US')} coins to go.</p>}
      {missione !== null && missione.fatta && (
        <button className="bottone sole" disabled={invio} onClick={apri}>
          Open it
        </button>
      )}
      {missione !== null && !missione.fatta && (
        <p>
          Free after {missione.ore} hours of studying. You're at {props.ore.toLocaleString('en-US')}.
        </p>
      )}
    </Finestra>
  )
}

/** Le probabilità, scritte come i valori nutrizionali sul retro di una scatola. */
function Etichetta({ pacchetto }: { pacchetto: Pacchetto }) {
  const righe = []
  for (const rarita of [
    'segreto',
    'leggendario',
    'epico',
    'raro',
    'non_comune',
    'comune',
    'monete',
  ] as const) {
    const quanto = pacchetto.probabilita[rarita]
    if (quanto > 0) {
      righe.push({ rarita, nome: rarita === 'monete' ? 'Coins' : RARITA[rarita].nome, quanto })
    }
  }
  return (
    <section className="valori" aria-label="Odds">
      <h3>Odds Facts</h3>
      <p className="porzione">
        <span>{pacchetto.quanti} things inside</span>
        <span>{pacchetto.si_sceglie ? 'You keep 1' : 'You keep them all'}</span>
      </p>
      <p className="colonne">
        <span>Each thing can be</span>
        <span>Chance</span>
      </p>
      <ul>
        {righe.map((riga) => (
          <li key={riga.rarita} data-rarita={riga.rarita}>
            <span>{riga.nome}</span>
            <strong>{percento(riga.quanto)}</strong>
          </li>
        ))}
      </ul>
      <p className="note">
        {pacchetto.garantito !== null && (
          <strong>At least one {RARITA[pacchetto.garantito].nome} or better. </strong>
        )}
        {pacchetto.probabilita_scelta > 0 &&
          pacchetto.probabilita_scelta + '% of these also hide a "' + NOMI.scelta + '" tray. '}
        If you already own something, it turns into coins. The odds are the same for everyone.
      </p>
    </section>
  )
}

// ---------- L'apertura ----------

const ATTESA = 1500 // millisecondi in cui il pacchetto trema prima di aprirsi: come in Pacchetti.css

/** A tutto schermo: il pacchetto si apre, le cose escono coperte e si girano una alla volta, o tutte insieme. */
function Spacchetta({ apertura, finita }: { apertura: Apertura; finita: (saldo: number) => void }) {
  const calma = useCalma()
  const finestra = useRef<HTMLDialogElement>(null)
  const soloScelta = apertura.pescate.length === 0
  const [chiuso, setChiuso] = useState(!calma && !soloScelta)
  const [girate, setGirate] = useState<number[]>([])
  const [feste, setFeste] = useState<Oggetto[]>([]) // da festeggiare, una dopo l'altra
  const [sceglie, setSceglie] = useState(soloScelta)
  const [saldo, setSaldo] = useState(apertura.saldo)

  useEffect(() => {
    finestra.current!.showModal()
  }, [])
  useEffect(() => {
    if (chiuso) {
      const attesa = setTimeout(() => setChiuso(false), ATTESA)
      return () => clearTimeout(attesa)
    }
  }, [chiuso])

  function gira(posti: number[]) {
    setGirate([...girate, ...posti])
    const nuove = []
    for (const posto of posti) {
      const carta = apertura.pescate[posto]
      if (meritaFesta(carta)) {
        nuove.push(carta.oggetto!)
      }
    }
    setFeste(nuove)
  }

  return (
    <dialog
      ref={finestra}
      className="apertura"
      aria-label="What you got"
      onClose={(evento) => {
        // si chiude anche la festa, che è una finestra dentro questa: lì non è finito niente
        if (evento.target === finestra.current) {
          finita(saldo)
        }
      }}
    >
      {!sceglie && (
        <div className={chiuso ? 'pacchetto chiuso' : 'pacchetto'}>
          <FotoPacchetto tipo={apertura.tipo} aperto={!chiuso} />
        </div>
      )}
      {!chiuso && !sceglie && (
        <Carte
          carte={apertura.pescate}
          girate={girate}
          gira={gira}
          vassoio={apertura.da_scegliere !== null}
          avanti={() => {
            if (apertura.da_scegliere === null) {
              finestra.current!.close()
            } else {
              setSceglie(true)
            }
          }}
        />
      )}
      {sceglie && (
        <Vassoio
          scelta={apertura.da_scegliere!}
          tenuto={(carta) => {
            setSaldo(carta.saldo)
            if (meritaFesta(carta)) {
              setFeste([carta.oggetto!])
            }
          }}
          chiudi={() => finestra.current!.close()}
        />
      )}
      {feste.length > 0 && (
        <Trionfo key={feste[0].id} oggetto={feste[0]} chiudi={() => setFeste(feste.slice(1))} />
      )}
    </dialog>
  )
}

function Carte(props: {
  carte: CosaUscita[]
  girate: number[]
  gira: (posti: number[]) => void
  vassoio: boolean
  avanti: () => void
}) {
  const { carte, girate, gira } = props
  const tutto = useRef<HTMLDivElement>(null)
  const coperte: number[] = []
  for (let posto = 0; posto < carte.length; posto++) {
    if (!girate.includes(posto)) {
      coperte.push(posto)
    }
  }

  // la carta appena girata non è più un pulsante: il fuoco passa alla prossima, o al pulsante in fondo
  useEffect(() => {
    tutto.current!.querySelector<HTMLElement>('.retro, .fine')!.focus()
  }, [girate])

  let detto = ''
  if (girate.length > 0) {
    detto = descrivi(carte[girate[girate.length - 1]])
  }
  if (girate.length > 1 && coperte.length === 0) {
    detto = carte.map(descrivi).join('. ')
  }
  return (
    <div className="uscite" ref={tutto}>
      <h2>{coperte.length > 0 ? "What's inside?" : 'All yours'}</h2>
      <ul className="carte">
        {carte.map((carta, posto) => (
          <li key={posto} style={{ '--posto': posto } as React.CSSProperties}>
            {girate.includes(posto) && <CartaScoperta carta={carta} />}
            {!girate.includes(posto) && (
              <button
                className="cosa retro"
                aria-label={'Turn over thing ' + (posto + 1) + ' of ' + carte.length}
                onClick={() => gira([posto])}
              >
                <Icona disegno={STELLA} />
              </button>
            )}
          </li>
        ))}
      </ul>
      <p className="nascosto" role="status">
        {detto}
      </p>
      {coperte.length > 0 && (
        <button className="bottone chiaro" onClick={() => gira(coperte)}>
          Turn {coperte.length === 1 ? 'it' : 'them all'} over
        </button>
      )}
      {coperte.length === 0 && (
        <button className="bottone sole fine" onClick={props.avanti}>
          {props.vassoio ? "There's a tray too: take your pick" : 'Back to the shop'}
        </button>
      )}
    </div>
  )
}

function descrivi(carta: CosaUscita): string {
  if (carta.oggetto === null) {
    return carta.monete + ' coins'
  }
  const rarita = RARITA[carta.oggetto.rarita].nome
  if (carta.doppione) {
    return carta.oggetto.nome + ', ' + rarita + '. You had it, so you get ' + carta.monete + ' coins'
  }
  return carta.oggetto.nome + ', ' + rarita + ', new'
}

function CartaScoperta({ carta }: { carta: CosaUscita }) {
  const { oggetto } = carta
  if (oggetto === null) {
    return (
      <div className="cosa" data-rarita="monete">
        <span className="moneta-grande" aria-hidden="true" />
        <strong className="nome">+{carta.monete} coins</strong>
      </div>
    )
  }
  return (
    <div className="cosa" data-rarita={oggetto.rarita}>
      <FotoOggetto oggetto={oggetto} />
      <strong className="nome">{oggetto.nome}</strong>
      <CartellinoRarita rarita={oggetto.rarita} />
      {carta.doppione && <span className="resto">Had it: +{carta.monete} coins</span>}
      {!carta.doppione && <Indossa oggetto={oggetto} />}
    </div>
  )
}

/** Per mettersi subito una cosa appena trovata: sugli scaffali non c'è sempre. */
function Indossa({ oggetto }: { oggetto: Oggetto }) {
  const { utente, cambia } = useUtente()
  const [invio, setInvio] = useState(false)
  const [errore, setErrore] = useState('')
  const poster = oggetto.posto === 'banner'

  async function metti() {
    setInvio(true)
    setErrore('')
    try {
      const nuovo = await cambiaUtente(modifichePer(utente, oggetto, true))
      cambia({ ...nuovo, monete: utente.monete }) // quelle appena uscite si vedono alla fine
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
    setInvio(false)
  }

  if (haAddosso(utente, oggetto)) {
    return <span className="resto">{poster ? 'On your wall' : 'Wearing it'}</span>
  }
  return (
    <>
      <button className="bottone chiaro piccolo" disabled={invio} onClick={metti}>
        {poster ? 'Hang it up' : 'Wear it'}
        <span className="nascosto"> ({oggetto.nome})</span>
      </button>
      {errore !== '' && <Guasto messaggio={errore} />}
    </>
  )
}

// ---------- Il vassoio: tre cose, se ne tiene una ----------

function Vassoio(props: {
  scelta: DaScegliere
  tenuto: (carta: CosaUscita & { saldo: number }) => void
  chiudi: () => void
}) {
  const { oggetti } = props.scelta
  const titolo = useRef<HTMLHeadingElement>(null)
  const [scelto, setScelto] = useState<Oggetto | null>(null)
  const [preso, setPreso] = useState<CosaUscita | null>(null)
  const [errore, setErrore] = useState('')
  const [invio, setInvio] = useState(false)

  useEffect(() => titolo.current!.focus(), [preso])

  async function tieni() {
    setInvio(true)
    setErrore('')
    try {
      const carta = await tieniUno(props.scelta.id, scelto!.id)
      setPreso(carta)
      props.tenuto(carta)
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
    setInvio(false)
  }

  if (preso !== null) {
    return (
      <div className="uscite">
        <h2 ref={titolo} tabIndex={-1}>
          {preso.doppione ? 'Swapped for coins' : 'Good pick'}
        </h2>
        <ul className="carte">
          <li>
            <CartaScoperta carta={preso} />
          </li>
        </ul>
        <button className="bottone sole" onClick={props.chiudi}>
          Back to the shop
        </button>
      </div>
    )
  }
  return (
    <div className="uscite">
      <h2 ref={titolo} tabIndex={-1}>
        Take one
      </h2>
      <p>The other two go back on the shelf. No rush: the tray waits for you.</p>
      <div className="carte" role="radiogroup" aria-label="Three things, you keep one">
        {oggetti.map(({ oggetto, rarita, posseduto }, posto) => (
          <label
            key={oggetto.id}
            className="cosa da-prendere"
            data-rarita={rarita}
            style={{ '--posto': posto } as React.CSSProperties}
          >
            <input
              className="nascosto"
              type="radio"
              name="vassoio"
              checked={scelto?.id === oggetto.id}
              onChange={() => setScelto(oggetto)}
            />
            <FotoOggetto oggetto={oggetto} />
            <strong className="nome">{oggetto.nome}</strong>
            <CartellinoRarita rarita={rarita} />
            {posseduto && <span className="resto">You have it: coins instead</span>}
          </label>
        ))}
      </div>
      {errore !== '' && <Guasto messaggio={errore} />}
      <div className="fila">
        <button className="bottone sole" disabled={scelto === null || invio} onClick={tieni}>
          {scelto === null ? 'Pick one first' : 'Keep the ' + scelto.nome}
        </button>
        <button className="bottone chiaro" onClick={props.chiudi}>
          Decide later
        </button>
      </div>
    </div>
  )
}

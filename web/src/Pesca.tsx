// La pesca: si guarda cosa può uscire, si lancia, e il server decide. Le scene in 3D stanno in Lago3D.tsx.
// Niente fretta e niente soldi veri. Per i leggendari e i segreti c'è la festa a tutto schermo di Trionfo.tsx.
import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { cambiaUtente, leggiPesca, leggiUtente, pesca } from './api.ts'
import type { Oggetto, Pesca as Dati, Pescabile, Pescata, Utente } from './api.ts'
import { effetto } from './chiamate.ts'
import type { Effetto } from './chiamate.ts'
import type { Momento, Stato } from './Lago3D.tsx'
import { CartellinoRarita, FotoOggetto, Monete, Riparo, Scena } from './Pezzi.tsx'
import { haAddosso, indossa, meritaFesta, modifichePer, soloDiSid } from './aspetto.ts'
import { useUtente } from './contesto.ts'
import { useCalma } from './schermo.ts'
import { messaggioDi, percento } from './testi.ts'
import { Trionfo } from './Trionfo.tsx'
import './Pesca.css'

const Lago = lazy(() => import('./Lago3D.tsx'))

const SUONI: Partial<Record<Momento, Effetto>> = {
  calma: 'lancio',
  strattone: 'abbocca',
  esplosione: 'tuffo',
}

const GARANTITE: Pescabile[] = ['raro', 'epico', 'leggendario', 'segreto'] // cosa può uscire nella pescata garantita

export default function Pesca() {
  const { utente, cambia } = useUtente()
  const calma = useCalma()
  const [dati, setDati] = useState<Dati | null>(null)
  const [stato, setStato] = useState<Stato>('pronti')
  const [momento, setMomento] = useState<Momento>('pronti')
  const [pescata, setPescata] = useState<Pescata | null>(null)
  const [senzaScena, setSenzaScena] = useState(false) // il laghetto in 3D non c'è: si va dritti al risultato
  const [festeggiata, setFesteggiata] = useState(false)
  const [durante, setDurante] = useState(0) // le monete da mostrare finché non si sa cosa è uscito
  const [errore, setErrore] = useState('')

  useEffect(() => {
    leggiPesca()
      .then(setDati)
      .catch((guasto) => setErrore(messaggioDi(guasto)))
  }, [])

  const finita = useCallback(() => setStato('risultato'), [])

  /** Se il server dice no, monete o pescata gratis sono cambiate da un altro schermo. */
  async function rileggi() {
    try {
      cambia(await leggiUtente())
      setDati(await leggiPesca())
    } catch {
      // resta quello che si sapeva prima
    }
  }

  async function lancia(gratis: boolean) {
    setStato('pesca')
    setPescata(null)
    setFesteggiata(false)
    setDurante(utente.monete - (gratis ? 0 : dati!.prezzo))
    setErrore('')
    try {
      const uscita = await pesca(gratis)
      setPescata(uscita)
      setDati({
        ...dati!,
        gratis_disponibile: dati!.gratis_disponibile && !gratis,
        mancano_alla_garanzia: uscita.mancano_alla_garanzia,
      })
      cambia({ ...utente, monete: uscita.saldo })
    } catch (guasto) {
      setStato('pronti')
      setErrore(messaggioDi(guasto))
      rileggi()
    }
  }

  let adesso = stato
  if (stato === 'pesca' && (calma || senzaScena) && pescata !== null) {
    adesso = 'risultato' // con "Less motion", o senza la scena, si vede subito cosa è uscito
  }
  const oggetto = pescata?.oggetto ?? null
  let avatar = utente.avatar
  if (adesso === 'risultato' && oggetto !== null && oggetto.posto !== 'banner' && !soloDiSid(oggetto.posto)) {
    avatar = indossa(avatar, oggetto.posto, oggetto.id)
  }
  const rara = pescata !== null && meritaFesta(pescata)
  const uscito = adesso === 'risultato'
  const festa = uscito && rara && !festeggiata

  // finché si pesca il suono segue la scena; senza la scena resta quello di cosa è uscito
  useEffect(() => {
    const suono = SUONI[momento]
    if (suono !== undefined) {
      effetto(suono)
    }
  }, [momento])
  useEffect(() => {
    if (uscito) {
      effetto(rara ? 'premio' : 'trovato')
    }
  }, [uscito, rara])

  const colorata = momento !== 'pronti' && momento !== 'calma' && pescata !== null

  return (
    <Scena
      luogo="fishing"
      titolo="Fishing"
      classe="pesca"
      accanto={
        <p className="borsellino">
          <span className="nascosto">You have </span>
          <Monete quante={adesso === 'pesca' ? durante : utente.monete} />
        </p>
      }
    >
      <div className="cielo" data-esce={colorata ? (pescata.rarita ?? 'monete') : undefined}>
        <img className="ferma" src="/scene/lago.webp" alt="" />
        <Riparo suRotto={() => setSenzaScena(true)}>
          <Suspense fallback={null}>
            <Lago
              avatar={avatar}
              stato={adesso}
              pescata={pescata}
              momento={momento}
              suMomento={setMomento}
              finita={finita}
            />
          </Suspense>
        </Riparo>
      </div>
      <main className="sponda">
        {adesso === 'pronti' && (
          <div className="cartellino">
            {dati === null && errore === '' && <p role="status">Getting the rod…</p>}
            {dati !== null && (
              <Prima dati={dati} monete={utente.monete} lancia={lancia} tornato={pescata !== null} />
            )}
            {errore !== '' && (
              <p className="errore" role="alert">
                {errore}
              </p>
            )}
          </div>
        )}
        {adesso === 'pesca' && <Lanciata />}
        {festa && <Trionfo oggetto={oggetto!} chiudi={() => setFesteggiata(true)} />}
        {adesso === 'risultato' && pescata !== null && !festa && (
          <Uscita pescata={pescata} utente={utente} cambia={cambia} ancora={() => setStato('pronti')} />
        )}
      </main>
    </Scena>
  )
}

// ---------- Prima del lancio ----------

/** Le probabilità di questa pescata, per cento: quando è quella garantita restano solo le rarità alte. */
function probabilitaDi(dati: Dati): { rarita: Pescabile | 'monete'; quanto: number }[] {
  const righe: { rarita: Pescabile | 'monete'; quanto: number }[] = []
  let voci: Pescabile[] = ['comune', 'non_comune', ...GARANTITE]
  let totale = 100
  if (dati.mancano_alla_garanzia === 1) {
    voci = GARANTITE
    totale = 0
    for (const rarita of voci) {
      totale += dati.probabilita[rarita]
    }
  }
  for (const rarita of voci) {
    const quanto = dati.probabilita[rarita]
    if (quanto > 0) {
      righe.push({ rarita, quanto: (quanto / totale) * 100 })
    }
  }
  if (dati.mancano_alla_garanzia > 1) {
    righe.push({ rarita: 'monete', quanto: dati.probabilita.monete })
  }
  return righe
}

function Prima(props: {
  dati: Dati
  monete: number
  tornato: boolean // da una pescata appena fatta
  lancia: (gratis: boolean) => void
}) {
  const { dati, monete, tornato } = props
  const titolo = useRef<HTMLHeadingElement>(null)
  const mancano = dati.prezzo - monete
  const garantita = dati.mancano_alla_garanzia === 1

  // il pulsante appena premuto è sparito: il fuoco va sul titolo, non sul lancio, che costa monete
  useEffect(() => {
    if (tornato) {
      titolo.current!.focus()
    }
  }, [tornato])

  return (
    <>
      <h2 ref={titolo} tabIndex={-1}>
        {garantita ? 'This cast is rare or better' : "What's in the water"}
      </h2>
      <ul className="probabilita">
        {probabilitaDi(dati).map((riga) => (
          <li key={riga.rarita}>
            {riga.rarita === 'monete' && <span className="rarita sacchetto">Coins</span>}
            {riga.rarita !== 'monete' && <CartellinoRarita rarita={riga.rarita} />}
            <strong>{percento(riga.quanto)}</strong>
          </li>
        ))}
      </ul>
      {!garantita && <p>Rare or better within {dati.mancano_alla_garanzia} casts, guaranteed.</p>}
      <p>Catch something twice and you get coins back.</p>
      {dati.gratis_disponibile && (
        <button className="bottone sole" onClick={() => props.lancia(true)}>
          Cast for free
        </button>
      )}
      {!dati.gratis_disponibile && (
        <>
          <button className="bottone sole" disabled={mancano > 0} onClick={() => props.lancia(false)}>
            Cast for <Monete quante={dati.prezzo} />
          </button>
          <p className="aiuto">
            {mancano > 0 && mancano.toLocaleString('en-US') + ' coins to go. '}
            You get a free cast every day you study.
          </p>
        </>
      )}
    </>
  )
}

// ---------- La scena ----------

/** Il pulsante del lancio è sparito: il fuoco aspetta qui, e chi non vede la scena sente che qualcosa succede. */
function Lanciata() {
  const riga = useRef<HTMLParagraphElement>(null)
  useEffect(() => riga.current!.focus(), [])
  return (
    <p className="nascosto" tabIndex={-1} ref={riga}>
      The line is in the water. Waiting for a bite…
    </p>
  )
}

// ---------- Cosa è uscito ----------

function Uscita(props: {
  pescata: Pescata
  utente: Utente
  cambia: (utente: Utente) => void
  ancora: () => void
}) {
  const { pescata, utente } = props
  const { oggetto } = pescata
  const titolo = useRef<HTMLHeadingElement>(null)
  const [errore, setErrore] = useState('')
  const [invio, setInvio] = useState(false)

  // la scena è finita: chi usa la tastiera o ascolta la pagina riparte da qui
  useEffect(() => titolo.current!.focus(), [])

  async function metti(nuovo: Oggetto) {
    setInvio(true)
    setErrore('')
    try {
      props.cambia(await cambiaUtente(modifichePer(utente, nuovo, true)))
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
    setInvio(false)
  }

  const poster = oggetto?.posto === 'banner'
  let frase = "It's yours."
  if (oggetto === null) {
    frase = 'They are already in your pocket.'
  } else if (pescata.doppione) {
    frase = 'You already had this one, so you get ' + pescata.monete.toLocaleString('en-US') + ' coins back.'
  } else if (haAddosso(utente, oggetto)) {
    frase = poster ? "It's on your wall." : "You're wearing it."
  } else if (poster && utente.banner === 'caricato') {
    frase = "It's yours. On your wall it takes the place of your own picture."
  }

  return (
    <div className="cartellino uscita">
      {oggetto !== null && <FotoOggetto oggetto={oggetto} />}
      <div>
        <h2 ref={titolo} tabIndex={-1}>
          {oggetto === null ? '+' + pescata.monete + ' coins' : oggetto.nome}
        </h2>
        {pescata.rarita !== null && <CartellinoRarita rarita={pescata.rarita} />}
        <p>{frase}</p>
      </div>
      {errore !== '' && (
        <p className="errore" role="alert">
          {errore}
        </p>
      )}
      <div className="seguito">
        {oggetto !== null && !pescata.doppione && !haAddosso(utente, oggetto) && (
          <button className="bottone" disabled={invio} onClick={() => metti(oggetto)}>
            {poster ? 'Hang it up' : 'Wear it'}
          </button>
        )}
        <button className="bottone chiaro" onClick={props.ancora}>
          Back to the pond
        </button>
        <Link className="link" to="/shop">
          Go to the shop
        </Link>
      </div>
    </div>
  )
}

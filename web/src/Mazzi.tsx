// Un mazzo di flashcard: le carte, scriverne di nuove, e il ripasso di quelle in scadenza oggi.
// Quando una carta torna lo decide il server: chi la sapeva la rivede sempre più tardi.
import { useCallback, useEffect, useRef, useState } from 'react'
import { apriMazzo, creaCarta, eliminaCarta, eliminaMazzo, leggiRipasso, votaCarta } from './api.ts'
import type { CartaDaRipassare, MazzoAperto } from './api.ts'
import { AreaLettura } from './Lettura.tsx'
import { Conferma } from './Mappe.tsx'
import { Carta } from './Materiali.tsx'
import { Icona } from './Pezzi.tsx'
import { messaggioDi } from './testi.ts'

/** Le carte da rivedere oggi, scritte sempre uguali: "1 card to review today". */
export function daRivedere(quante: number): string {
  if (quante === 0) {
    return 'nothing to review today'
  }
  return quante + (quante === 1 ? ' card' : ' cards') + ' to review today'
}

export function Mazzo({ id, tolto }: { id: string; tolto: () => void }) {
  const [mazzo, setMazzo] = useState<MazzoAperto | null>(null)
  const [oggi, setOggi] = useState<CartaDaRipassare[]>([])
  const [ripassa, setRipassa] = useState(false)
  const [sicuro, setSicuro] = useState(false)
  const [errore, setErrore] = useState('')

  const carica = useCallback(async () => {
    try {
      const [aperto, ripasso] = await Promise.all([apriMazzo(id), leggiRipasso(id)])
      setMazzo(aperto)
      setOggi(ripasso.carte)
      setErrore('')
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }, [id])

  useEffect(() => {
    const primo = setTimeout(carica, 0)
    return () => clearTimeout(primo)
  }, [carica])

  async function togliCarta(idCarta: string) {
    try {
      await eliminaCarta(idCarta)
      await carica()
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }

  async function togliMazzo() {
    try {
      await eliminaMazzo(id)
      tolto()
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }

  const avviso = errore !== '' && (
    <p className="errore" role="alert">
      {errore}
    </p>
  )
  if (mazzo === null) {
    return avviso || <p role="status">Opening the deck…</p>
  }
  if (ripassa) {
    return (
      <Ripasso
        carte={oggi}
        fine={() => {
          setRipassa(false)
          carica()
        }}
      />
    )
  }
  return (
    <div className="mazzo">
      {avviso}
      {oggi.length > 0 && (
        <button className="bottone" onClick={() => setRipassa(true)}>
          Review {oggi.length === 1 ? '1 card' : oggi.length + ' cards'}
        </button>
      )}
      {oggi.length === 0 && mazzo.carte.length > 0 && (
        <p>Nothing to review today. The cards come back when you're about to forget them.</p>
      )}
      {mazzo.posso_cambiarlo && <NuovaCarta idMazzo={id} fatta={carica} />}
      {mazzo.carte.length > 0 && (
        <AreaLettura titolo="Cards">
          <ul className="carte-scritte">
            {mazzo.carte.map((carta) => (
              <li key={carta.id}>
                <p>
                  <strong>{carta.fronte}</strong>
                </p>
                <p>{carta.retro}</p>
                {mazzo.posso_cambiarlo && (
                  <button
                    type="button"
                    className="chiudi"
                    aria-label={'Delete the card ' + carta.fronte}
                    onClick={() => togliCarta(carta.id)}
                  >
                    <Icona disegno="M6 6l12 12M18 6L6 18" />
                  </button>
                )}
              </li>
            ))}
          </ul>
        </AreaLettura>
      )}
      {mazzo.posso_cambiarlo && !sicuro && (
        <button className="link" onClick={() => setSicuro(true)}>
          Delete this deck
        </button>
      )}
      {sicuro && (
        <Conferma
          frase="Its cards go away for everyone in this room, and there is no way back."
          si={togliMazzo}
          no={() => setSicuro(false)}
        />
      )}
    </div>
  )
}

function NuovaCarta({ idMazzo, fatta }: { idMazzo: string; fatta: () => Promise<void> }) {
  const [fronte, setFronte] = useState('')
  const [retro, setRetro] = useState('')
  const [invio, setInvio] = useState(false)
  const [errore, setErrore] = useState('')
  const primo = useRef<HTMLInputElement>(null)

  async function aggiungi() {
    setInvio(true)
    try {
      await creaCarta(idMazzo, fronte.trim(), retro.trim())
      setFronte('')
      setRetro('')
      setErrore('')
      primo.current!.focus() // di solito se ne scrivono tante di fila
      await fatta()
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
    setInvio(false)
  }

  return (
    <form
      className="idea"
      onSubmit={(evento) => {
        evento.preventDefault()
        aggiungi()
      }}
    >
      <label className="campo">
        <span>Question</span>
        <input
          ref={primo}
          required
          pattern=".*\S.*"
          maxLength={500}
          value={fronte}
          onChange={(evento) => setFronte(evento.target.value)}
        />
      </label>
      <label className="campo">
        <span>Answer</span>
        <input
          required
          pattern=".*\S.*"
          maxLength={2000}
          value={retro}
          onChange={(evento) => setRetro(evento.target.value)}
        />
      </label>
      {errore !== '' && (
        <p className="errore" role="alert">
          {errore}
        </p>
      )}
      <button className="bottone chiaro" disabled={invio}>
        Add card
      </button>
    </form>
  )
}

// ---------- Il ripasso ----------

type VotoCarta = 'again' | 'hard' | 'good' | 'easy'
// gli stessi nomi del ripasso in gruppo, in Stanza.tsx
const VOTI: { voto: VotoCarta; nome: string }[] = [
  { voto: 'again', nome: 'Forgot it' },
  { voto: 'hard', nome: 'Hard' },
  { voto: 'good', nome: 'Good' },
  { voto: 'easy', nome: 'Easy' },
]

function quandoTorna(giorni: number): string {
  if (giorni === 0) {
    return "You'll see that one again in a moment."
  }
  if (giorni === 1) {
    return "You'll see that one again tomorrow."
  }
  return "You'll see that one again in " + giorni + ' days.'
}

function Ripasso({ carte, fine }: { carte: CartaDaRipassare[]; fine: () => void }) {
  const [coda, setCoda] = useState(carte) // la prima è quella in mano
  const [sapute, setSapute] = useState(0)
  const [volta, setVolta] = useState(0) // quante carte ho votato: anche se è la stessa, riparte dal davanti
  const [girata, setGirata] = useState(false)
  const [invio, setInvio] = useState(false)
  const [frase, setFrase] = useState('')
  const [errore, setErrore] = useState('')

  if (coda.length === 0) {
    return (
      <div className="mazzo">
        <h3 role="status">Done for today. {sapute === 1 ? '1 card' : sapute + ' cards'} reviewed.</h3>
        <p>{frase}</p>
        <button className="bottone" onClick={fine}>
          Back to the deck
        </button>
      </div>
    )
  }

  const carta = coda[0]

  async function vota(voto: VotoCarta) {
    setInvio(true)
    try {
      const { giorni } = await votaCarta(carta.id, voto)
      const resto = coda.slice(1)
      if (giorni === 0) {
        setCoda([...resto, carta]) // va in fondo: si rivede prima di finire
      } else {
        setCoda(resto)
        setSapute(sapute + 1)
      }
      setFrase(quandoTorna(giorni))
      setErrore('')
      setGirata(false)
      setVolta(volta + 1)
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
    setInvio(false)
  }

  return (
    <div className="mazzo">
      <p>{coda.length === 1 ? 'Last card' : coda.length + ' cards to go'}</p>
      <AreaLettura titolo="Card">
        <div className="mazzetto">
          <Carta key={volta} carta={carta} girata={girata} gira={() => setGirata(!girata)} />
        </div>
      </AreaLettura>
      {errore !== '' && (
        <p className="errore" role="alert">
          {errore}
        </p>
      )}
      {girata && (
        <div className="fila" role="group" aria-label="How well did you know it?">
          {VOTI.map(({ voto, nome }) => (
            <button key={voto} className="bottone chiaro" disabled={invio} onClick={() => vota(voto)}>
              {nome}
            </button>
          ))}
        </div>
      )}
      {!girata && <p role="status">{frase}</p>}
      <button className="link" onClick={fine}>
        Stop here
      </button>
    </div>
  )
}

// Una mappa concettuale fatta a mano, o copiata da quella dell'AI. Si tocca un'idea e sotto si cambia: il disegno si
// mette a posto da solo, quindi non c'è niente da trascinare e funziona uguale con il dito e con la tastiera.
import { useCallback, useEffect, useRef, useState } from 'react'
import { apriMappa, cambiaMappa, creaMappa, eliminaMappa } from './api.ts'
import type { Mappa, MappaAperta } from './api.ts'
import { creaAlbero, Rami } from './Materiali.tsx'
import type { Ramo } from './Materiali.tsx'
import { messaggioDi } from './testi.ts'

const MASSIMO_IDEE = 100 // come nel server
const ATTESA = 700 // millisecondi dopo l'ultimo cambiamento, prima di salvare

/** Una mappa nuova ha già l'idea da cui si parte: il suo nome. */
export function mappaNuova(nome: string): Mappa {
  return { nodi: [{ id: 'inizio', testo: nome, pagina: null }], archi: [] }
}

interface ProprietaMappa {
  id: string
  apriCopia: (id: string) => void
  tolta: () => void
}

export function MappaAMano({ id, apriCopia, tolta }: ProprietaMappa) {
  const [aperta, setAperta] = useState<MappaAperta | null>(null)
  const [errore, setErrore] = useState('')

  useEffect(() => {
    apriMappa(id).then(setAperta, (guasto) => setErrore(messaggioDi(guasto)))
  }, [id])

  async function copia() {
    try {
      const nuova = await creaMappa(aperta!.nome, aperta!.id_gruppo, aperta!.mappa)
      apriCopia(nuova.id)
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }

  if (errore !== '') {
    return (
      <p className="errore" role="alert">
        {errore}
      </p>
    )
  }
  if (aperta === null) {
    return <p role="status">Opening the map…</p>
  }
  if (!aperta.posso_cambiarla) {
    return (
      <>
        <Disegno mappa={aperta.mappa} scelto={null} />
        <button className="bottone chiaro" onClick={copia}>
          Make my own copy to change
        </button>
      </>
    )
  }
  return <Editore aperta={aperta} tolta={tolta} />
}

// ---------- Il disegno ----------

/** Un'idea nel punto in cui si vede: la stessa può comparire due volte, sotto due idee diverse. */
interface Scelto {
  id: string
  da: string | null
}

function Disegno(props: { mappa: Mappa; scelto: Scelto | null; scegli?: (ramo: Ramo) => void }) {
  const { mappa, scelto, scegli } = props

  function riquadro(ramo: Ramo) {
    const classe = ramo.ripetuto ? 'concetto ripetuto' : 'concetto'
    if (scegli === undefined) {
      return <span className={classe}>{ramo.testo}</span>
    }
    const eLui = scelto !== null && scelto.id === ramo.id && scelto.da === ramo.da
    return (
      <button type="button" className={classe} aria-pressed={eLui} onClick={() => scegli(ramo)}>
        {ramo.testo}
      </button>
    )
  }

  return (
    <div className="mappa" tabIndex={0} role="group" aria-label="Concept map">
      <Rami rami={creaAlbero(mappa)} disegna={riquadro} />
    </div>
  )
}

// ---------- Cambiarla ----------

/** Salva da sola poco dopo ogni cambiamento, e subito se si esce. */
function useSalvaDaSola(id: string) {
  const [stato, setStato] = useState('')
  const daSalvare = useRef<Mappa | null>(null)
  const occupato = useRef(false)
  const attesa = useRef(0)

  const salva = useCallback(async () => {
    if (occupato.current) {
      return // chi sta già salvando prende anche l'ultima versione
    }
    occupato.current = true
    while (daSalvare.current !== null) {
      const mappa = daSalvare.current
      daSalvare.current = null
      try {
        await cambiaMappa(id, { mappa })
        setStato('Saved')
      } catch (guasto) {
        if (daSalvare.current === null) {
          daSalvare.current = mappa // si riprova al prossimo cambiamento
        }
        setStato('Not saved yet. ' + messaggioDi(guasto))
        break
      }
    }
    occupato.current = false
  }, [id])

  useEffect(
    () => () => {
      clearTimeout(attesa.current)
      salva()
    },
    [salva],
  )

  function cambiata(mappa: Mappa) {
    daSalvare.current = mappa
    setStato('Saving…')
    clearTimeout(attesa.current)
    attesa.current = window.setTimeout(salva, ATTESA)
  }

  return { stato, cambiata }
}

/** Quello che resta togliendo un'idea: se ne vanno anche i rami che si raggiungevano solo passando da lei. */
function senza(mappa: Mappa, id: string): Mappa {
  const archi = mappa.archi.filter((arco) => arco.da !== id && arco.a !== id)
  const restano: string[] = []
  for (const radice of creaAlbero(mappa)) {
    if (radice.id !== id) {
      restano.push(radice.id)
    }
  }
  // l'elenco si allunga mentre lo si percorre: da ogni idea che resta si seguono le frecce
  for (const da of restano) {
    for (const arco of archi) {
      if (arco.da === da && !restano.includes(arco.a)) {
        restano.push(arco.a)
      }
    }
  }
  return {
    nodi: mappa.nodi.filter((nodo) => restano.includes(nodo.id)),
    archi: archi.filter((arco) => restano.includes(arco.da)),
  }
}

function Editore({ aperta, tolta }: { aperta: MappaAperta; tolta: () => void }) {
  const [mappa, setMappa] = useState(aperta.mappa)
  const [prima, setPrima] = useState<Mappa[]>([]) // com'era, per tornare indietro
  const [scelto, setScelto] = useState<Ramo | null>(null)
  const { stato, cambiata } = useSalvaDaSola(aperta.id)

  function cambia(nuova: Mappa) {
    setPrima([...prima, mappa])
    setMappa(nuova)
    cambiata(nuova)
  }

  function annulla() {
    const vecchia = prima[prima.length - 1]
    setPrima(prima.slice(0, -1))
    setMappa(vecchia)
    setScelto(null)
    cambiata(vecchia)
  }

  function aggiungi(sotto: string) {
    const id = crypto.randomUUID().slice(0, 8)
    cambia({
      nodi: [...mappa.nodi, { id, testo: 'New idea', pagina: null }],
      archi: [...mappa.archi, { da: sotto, a: id, relazione: '' }],
    })
    setScelto({ id, testo: 'New idea', pagina: null, da: sotto, relazione: '', ripetuto: false, figli: [] })
  }

  function collega(da: string, a: string) {
    cambia({ nodi: mappa.nodi, archi: [...mappa.archi, { da, a, relazione: '' }] })
  }

  function rinomina(id: string, testo: string) {
    const nodi = mappa.nodi.map((nodo) => (nodo.id === id ? { ...nodo, testo } : nodo))
    cambia({ nodi, archi: mappa.archi })
  }

  function cambiaRelazione(da: string, a: string, relazione: string) {
    const archi = mappa.archi.map((arco) => (arco.da === da && arco.a === a ? { ...arco, relazione } : arco))
    cambia({ nodi: mappa.nodi, archi })
  }

  function togli(ramo: Ramo) {
    if (ramo.ripetuto) {
      // è solo una freccia verso un'idea che sta altrove
      const archi = mappa.archi.filter((arco) => arco.da !== ramo.da || arco.a !== ramo.id)
      cambia({ nodi: mappa.nodi, archi })
    } else {
      cambia(senza(mappa, ramo.id))
    }
    setScelto(null)
  }

  return (
    <div className="editore">
      <Disegno mappa={mappa} scelto={scelto} scegli={setScelto} />
      <div className="attorno">
        {scelto === null && <p>Tap an idea to change it or to add a branch.</p>}
        {scelto !== null && (
          <Idea
            key={scelto.id + scelto.da}
            ramo={scelto}
            mappa={mappa}
            rinomina={rinomina}
            cambiaRelazione={cambiaRelazione}
            aggiungi={aggiungi}
            collega={collega}
            togli={togli}
          />
        )}
        <div className="fila">
          <button className="bottone chiaro piccolo" disabled={prima.length === 0} onClick={annulla}>
            Undo
          </button>
          <span role="status">{stato}</span>
        </div>
      </div>
      <Nome aperta={aperta} tolta={tolta} />
    </div>
  )
}

interface ProprietaIdea {
  ramo: Ramo
  mappa: Mappa
  rinomina: (id: string, testo: string) => void
  cambiaRelazione: (da: string, a: string, relazione: string) => void
  aggiungi: (sotto: string) => void
  collega: (da: string, a: string) => void
  togli: (ramo: Ramo) => void
}

/** Quello che si può fare con l'idea toccata. I testi si salvano uscendo dal campo, o con Invio. */
function Idea({ ramo, mappa, rinomina, cambiaRelazione, aggiungi, collega, togli }: ProprietaIdea) {
  const [testo, setTesto] = useState(ramo.testo)
  const [relazione, setRelazione] = useState(ramo.relazione)
  const nuova = ramo.testo === 'New idea'

  function salvaTesto() {
    const pulito = testo.trim()
    const adesso = mappa.nodi.find((nodo) => nodo.id === ramo.id)!.testo
    if (pulito === '') {
      setTesto(adesso)
    } else if (pulito !== adesso) {
      rinomina(ramo.id, pulito)
    }
  }

  function salvaRelazione() {
    const arco = mappa.archi.find((altro) => altro.da === ramo.da && altro.a === ramo.id)!
    if (relazione.trim() !== arco.relazione) {
      cambiaRelazione(arco.da, arco.a, relazione.trim())
    }
  }

  // le idee a cui questa non porta ancora
  const collegabili = mappa.nodi.filter((nodo) => {
    const giaUnite = mappa.archi.some((arco) => arco.da === ramo.id && arco.a === nodo.id)
    return nodo.id !== ramo.id && !giaUnite
  })

  return (
    <form
      className="idea"
      onSubmit={(evento) => {
        evento.preventDefault()
        salvaTesto()
      }}
    >
      {!ramo.ripetuto && (
        <label className="campo">
          <span>Idea</span>
          <input
            maxLength={200}
            autoFocus={nuova}
            value={testo}
            onFocus={(evento) => nuova && evento.target.select()}
            onChange={(evento) => setTesto(evento.target.value)}
            onBlur={salvaTesto}
          />
        </label>
      )}
      {ramo.da !== null && (
        <label className="campo">
          <span>How they connect</span>
          <input
            maxLength={100}
            placeholder="causes, is part of, needs…"
            value={relazione}
            onChange={(evento) => setRelazione(evento.target.value)}
            onBlur={salvaRelazione}
            onKeyDown={(evento) => {
              if (evento.key === 'Enter') {
                salvaRelazione()
              }
            }}
          />
        </label>
      )}
      {!ramo.ripetuto && collegabili.length > 0 && (
        <label className="campo">
          <span>Also leads to</span>
          <select value="" onChange={(evento) => collega(ramo.id, evento.target.value)}>
            <option value="" disabled>
              Pick another idea
            </option>
            {collegabili.map((nodo) => (
              <option key={nodo.id} value={nodo.id}>
                {nodo.testo}
              </option>
            ))}
          </select>
        </label>
      )}
      <div className="fila">
        {!ramo.ripetuto && (
          <button
            type="button"
            className="bottone piccolo"
            disabled={mappa.nodi.length >= MASSIMO_IDEE}
            onClick={() => aggiungi(ramo.id)}
          >
            Add a branch
          </button>
        )}
        <button
          type="button"
          className="bottone chiaro piccolo"
          disabled={!ramo.ripetuto && senza(mappa, ramo.id).nodi.length === 0}
          onClick={() => togli(ramo)}
        >
          {ramo.ripetuto ? 'Remove this link' : 'Remove'}
        </button>
      </div>
    </form>
  )
}

/** Cambiare nome alla mappa, o buttarla. */
function Nome({ aperta, tolta }: { aperta: MappaAperta; tolta: () => void }) {
  const [nome, setNome] = useState(aperta.nome)
  const [salvato, setSalvato] = useState(aperta.nome)
  const [sicuro, setSicuro] = useState(false)
  const [errore, setErrore] = useState('')

  async function rinomina() {
    const pulito = nome.trim()
    if (pulito === '' || pulito === salvato) {
      setNome(salvato)
      return
    }
    try {
      await cambiaMappa(aperta.id, { nome: pulito })
      setSalvato(pulito)
      setErrore('')
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }

  async function elimina() {
    try {
      await eliminaMappa(aperta.id)
      tolta()
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }

  return (
    <details className="della-mappa">
      <summary>Rename or delete this map</summary>
      <form
        className="idea"
        onSubmit={(evento) => {
          evento.preventDefault()
          rinomina()
        }}
      >
        <label className="campo">
          <span>Name</span>
          <input
            maxLength={80}
            value={nome}
            onChange={(evento) => setNome(evento.target.value)}
            onBlur={rinomina}
          />
        </label>
        {errore !== '' && (
          <p className="errore" role="alert">
            {errore}
          </p>
        )}
        {!sicuro && (
          <button type="button" className="link" onClick={() => setSicuro(true)}>
            Delete this map
          </button>
        )}
        {sicuro && (
          <Conferma
            frase="It goes away for everyone in this room, and there is no way back."
            si={elimina}
            no={() => setSicuro(false)}
          />
        )}
      </form>
    </details>
  )
}

export function Conferma({ frase, si, no }: { frase: string; si: () => void; no: () => void }) {
  return (
    <div className="fermata" role="alert">
      <p>
        <strong>Delete it?</strong> {frase}
      </p>
      <div className="fila">
        <button type="button" className="bottone rosso piccolo" onClick={si}>
          Delete
        </button>
        <button type="button" className="bottone chiaro piccolo" onClick={no}>
          Keep it
        </button>
      </div>
    </div>
  )
}

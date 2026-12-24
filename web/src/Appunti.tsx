// Notes: il ripiano con i miei PDF e quelli dei miei gruppi. Il PDF aperto sta in DocumentoAperto.tsx.
import { useCallback, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { useNavigate, useSearchParams } from 'react-router'
import { eliminaDocumento, leggiDocumenti, leggiGruppi } from './api.ts'
import type { Documento, Gruppo } from './api.ts'
import { elencaLibri, eliminaConversazione, eliminaLibro, messaggioLibro } from './archivio.ts'
import type { Libro } from './archivio.ts'
import { useUtente } from './contesto.ts'
import { abbina } from './documenti.ts'
import type { Appunto } from './documenti.ts'
import { NuovoDocumento } from './NuovoDocumento.tsx'
import type { DaAggiungere } from './NuovoDocumento.tsx'
import { Finestra, Icona, Scelta, Scena } from './Pezzi.tsx'
import './Appunti.css'

const NIENTE_ARCHIVIO = "This browser doesn't let us store PDFs. A private window can cause this."

function statoDi(appunto: Appunto): string {
  const { libro, documento } = appunto
  if (documento !== null && !documento.pronto) {
    return 'Paused: ' + documento.pagine + (documento.pagine === 1 ? ' page is in' : ' pages are in')
  }
  if (libro !== null && documento !== null) {
    return 'Page ' + libro.pagina + ' of ' + libro.pagine
  }
  if (libro !== null) {
    return 'Page ' + libro.pagina + ' of ' + libro.pagine + ', just to read'
  }
  return documento!.pagine + ' pages, added by ' + documento!.caricato_da
}

export default function Appunti() {
  const { utente } = useUtente()
  const vai = useNavigate()
  const [parametri, setParametri] = useSearchParams()
  const diChi = parametri.get('group') ?? '' // vuoto = i miei
  const [libri, setLibri] = useState<Libro[] | null>(null)
  const [documenti, setDocumenti] = useState<Documento[]>([])
  const [gruppi, setGruppi] = useState<Gruppo[]>([])
  const [nuovo, setNuovo] = useState<DaAggiungere | null>(null)
  const [scelto, setScelto] = useState<Appunto | null>(null)
  const [errore, setErrore] = useState('') // del server
  const [erroreLibri, setErroreLibri] = useState('')
  const [trascina, setTrascina] = useState(false)
  const sceltaFile = useRef<HTMLInputElement>(null)

  const carica = useCallback(async () => {
    // i libri stanno qui: si vedono subito, anche se il server dorme
    try {
      setLibri(await elencaLibri())
    } catch {
      setLibri([])
      setErroreLibri(NIENTE_ARCHIVIO)
    }
    try {
      const [nuoviDocumenti, nuoviGruppi] = await Promise.all([leggiDocumenti(), leggiGruppi()])
      setDocumenti(nuoviDocumenti)
      setGruppi(nuoviGruppi.filter((gruppo) => gruppo.mio_stato === 'membro'))
      setErrore('')
    } catch (guasto) {
      setErrore(messaggioLibro(guasto))
    }
  }, [])

  useEffect(() => {
    const primo = setTimeout(carica, 0)
    return () => clearTimeout(primo)
  }, [carica])

  function aggiungi(file: File | undefined) {
    if (file !== undefined) {
      setNuovo({ file })
    }
  }

  function apri(appunto: Appunto) {
    const { libro, documento } = appunto
    if (documento !== null && !documento.pronto) {
      if (libro !== null) {
        setNuovo({ libro, mandate: documento.pagine })
      } else {
        setScelto(appunto) // il file non c'è più: si può solo togliere
      }
      return
    }
    vai('/notes/' + appunto.id)
  }

  async function togli(appunto: Appunto) {
    const { libro, documento } = appunto
    if (documento !== null && documento.posso_toglierlo) {
      await eliminaDocumento(documento.id)
      await eliminaConversazione(utente.id + documento.id)
    }
    if (libro !== null) {
      await eliminaLibro(libro.id)
    }
    setScelto(null)
    await carica()
  }

  const tutti = abbina(libri ?? [], documenti)
  const miei = tutti.filter((appunto) => (appunto.idGruppo ?? '') === diChi)
  const voci = [{ valore: '', testo: 'Mine' }]
  for (const gruppo of gruppi) {
    voci.push({ valore: gruppo.id, testo: gruppo.nome })
  }

  return (
    <Scena luogo="lofi" titolo="Notes" posti={miei.length + 1} classe="appunti">
      {[errore, erroreLibri].map(
        (frase) =>
          frase !== '' && (
            <div key={frase} className="errore avviso" role="alert">
              <p>{frase}</p>
              {frase === errore && (
                <>
                  <p>The PDFs in this browser are here and work anyway.</p>
                  <button className="bottone chiaro piccolo" onClick={carica}>
                    Try again
                  </button>
                </>
              )}
            </div>
          ),
      )}
      {gruppi.length > 0 && (
        <div className="di-chi">
          <Scelta
            titolo="Whose notes"
            nome="di-chi"
            voci={voci}
            scelto={diChi}
            cambia={(id) => setParametri(id === '' ? {} : { group: id }, { replace: true })}
          />
        </div>
      )}

      <ul
        className={trascina ? 'mensola trascina' : 'mensola'}
        onDragOver={(evento) => {
          evento.preventDefault()
          setTrascina(true)
        }}
        onDragLeave={() => setTrascina(false)}
        onDrop={(evento) => {
          evento.preventDefault()
          setTrascina(false)
          aggiungi(evento.dataTransfer.files[0])
        }}
      >
        <li className="posto">
          <div className="figura">
            <span className="posto-libero">
              <Icona disegno="M12 5v14M5 12h14" />
            </span>
          </div>
          <div className="etichetta">
            <button className="apri nome" onClick={() => sceltaFile.current!.click()}>
              Add a PDF
            </button>
            <span className="stato trascinabile">or drop it on the shelf</span>
            <input
              ref={sceltaFile}
              type="file"
              accept="application/pdf,.pdf"
              hidden
              onChange={(evento) => {
                aggiungi(evento.target.files?.[0])
                evento.target.value = '' // così si può riscegliere lo stesso file
              }}
            />
          </div>
        </li>
        {miei.map((appunto) => (
          <li className="posto" key={appunto.id}>
            <div className="figura">
              <Copertina appunto={appunto}>
                <button aria-label={'Options for ' + appunto.titolo} onClick={() => setScelto(appunto)}>
                  <Icona disegno="M5 12h.1M12 12h.1M19 12h.1" />
                </button>
              </Copertina>
            </div>
            <div className="etichetta">
              <button className="apri nome" onClick={() => apri(appunto)}>
                {appunto.titolo}
              </button>
              <span className="stato">{statoDi(appunto)}</span>
            </div>
          </li>
        ))}
      </ul>

      {nuovo !== null && (
        <NuovoDocumento
          inizio={nuovo}
          gruppi={gruppi}
          idGruppo={diChi}
          fatto={(id) => vai('/notes/' + id)}
          chiudi={() => {
            setNuovo(null)
            carica() // può averne lasciato uno a metà
          }}
        />
      )}
      {scelto !== null && (
        <Opzioni
          appunto={scelto}
          gruppo={gruppi.find((gruppo) => gruppo.id === scelto.idGruppo)}
          chiudi={() => setScelto(null)}
          togli={() => togli(scelto)}
          accendi={() => {
            setScelto(null)
            setNuovo({ libro: scelto.libro! })
          }}
        />
      )}
    </Scena>
  )
}

// ---------- Un volume sul ripiano ----------

const TELE = ['#8e3b32', '#1e4a7a', '#1f6b52', '#7a4e57', '#a15a1c'] // i colori delle copertine senza foto

/** La prima pagina del PDF. Chi il PDF non ce l'ha vede un volume rilegato con il titolo sopra. */
function Copertina({ appunto, children }: { appunto: Appunto; children: ReactNode }) {
  if (appunto.libro !== null) {
    return (
      <span className="volume ritratto">
        <img src={appunto.libro.copertina} alt="" />
        {children}
      </span>
    )
  }
  // un colore a caso, ma sempre lo stesso per lo stesso documento
  const tela = TELE[parseInt(appunto.id.slice(0, 4), 16) % TELE.length]
  return (
    <span className="volume ritratto rilegato" style={{ '--tela': tela } as React.CSSProperties}>
      <span aria-hidden="true">{appunto.titolo}</span>
      {children}
    </span>
  )
}

// ---------- La finestra con le opzioni ----------

interface ProprietaOpzioni {
  appunto: Appunto
  gruppo?: Gruppo
  chiudi: () => void
  togli: () => Promise<void>
  accendi: () => void
}

function megabyte(byte: number): string {
  return Math.max(byte / 1_000_000, 0.1).toFixed(1) + ' MB'
}

function Opzioni({ appunto, gruppo, chiudi, togli, accendi }: ProprietaOpzioni) {
  const { libro, documento } = appunto
  const [sicuro, setSicuro] = useState(false)
  const [errore, setErrore] = useState('')
  const suoDelServer = documento !== null && documento.posso_toglierlo

  async function conferma() {
    try {
      await togli()
    } catch (guasto) {
      setErrore(messaggioLibro(guasto))
    }
  }

  let cosaSparisce = 'Its highlights go with it, and there is no way back.'
  if (suoDelServer && gruppo === undefined) {
    cosaSparisce = 'Its highlights, your questions and what the AI made from it go too. Flashcards stay.'
  }
  if (suoDelServer && gruppo !== undefined) {
    cosaSparisce =
      'It disappears for everyone in ' + gruppo.nome + ', with what the AI made. Flashcards stay.'
  }
  if (documento !== null && !suoDelServer) {
    cosaSparisce = 'Only your copy of the PDF and your highlights go. The group keeps the document.'
  }

  return (
    <Finestra titolo={appunto.titolo} chiudi={chiudi}>
      <ul className="dettagli">
        {libro !== null && (
          <li>
            {libro.pagine} pages, {megabyte(libro.peso)} in this browser
          </li>
        )}
        {libro === null && <li>{documento!.pagine} pages. The PDF file isn't in this browser.</li>}
        {documento !== null && gruppo !== undefined && (
          <li>
            Shared with {gruppo.nome}, added by {documento.caricato_da}
          </li>
        )}
        {documento === null && libro!.copiaVietata && (
          <li>The publisher doesn't allow copying, so the AI stays off for it.</li>
        )}
        {documento === null && !libro!.copiaVietata && <li>Just to read: the AI hasn't seen it.</li>}
      </ul>
      {errore !== '' && (
        <p className="errore" role="alert">
          {errore}
        </p>
      )}
      {!sicuro && (
        <div className="fila">
          {documento === null && !libro!.copiaVietata && (
            <button className="bottone" onClick={accendi}>
              Let the AI read it
            </button>
          )}
          {(libro !== null || suoDelServer) && (
            <button className="bottone chiaro" onClick={() => setSicuro(true)}>
              Remove
            </button>
          )}
        </div>
      )}
      {sicuro && (
        <div className="fermata" role="alert">
          <p>
            <strong>Remove it?</strong> {cosaSparisce}
          </p>
          <div className="fila">
            <button className="bottone rosso piccolo" onClick={conferma}>
              Remove
            </button>
            <button className="bottone chiaro piccolo" onClick={() => setSicuro(false)}>
              Keep it
            </button>
          </div>
        </div>
      )}
    </Finestra>
  )
}

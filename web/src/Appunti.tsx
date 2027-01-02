// Il ripiano con i PDF di un'aula: li vede chi ne fa parte. Il PDF aperto sta in DocumentoAperto.tsx.
// Il ripiano sta nella pagina dell'aula (AulaAperta.tsx) e dentro la stanza dal vivo (NoteStanza.tsx).
import { useCallback, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { eliminaDocumento, leggiDocumenti } from './api.ts'
import type { Aula, Documento } from './api.ts'
import { elencaLibri, eliminaConversazione, eliminaLibro, ErroreLibro, messaggioLibro } from './archivio.ts'
import type { Libro } from './archivio.ts'
import type { ApriDocumento } from './AiutoAI.tsx'
import { PannelloStudio } from './Attrezzi.tsx'
import { useUtente } from './contesto.ts'
import { abbina } from './documenti.ts'
import type { Appunto } from './documenti.ts'
import { NuovoDocumento } from './NuovoDocumento.tsx'
import type { DaAggiungere } from './NuovoDocumento.tsx'
import { Finestra, Icona } from './Pezzi.tsx'
import './Appunti.css'

const NIENTE_ESEMPIO = "Our sample didn't load. Try again, or add a PDF of yours."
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

interface ProprietaAppunti {
  aula: Aula
  apri: ApriDocumento
  dalVivo?: boolean // dentro la stanza: gli attrezzi di studio lì stanno accanto a ogni PDF
}

export default function Appunti({ aula, apri, dalVivo = false }: ProprietaAppunti) {
  const { utente } = useUtente()
  const [libri, setLibri] = useState<Libro[] | null>(null)
  const [documenti, setDocumenti] = useState<Documento[] | null>(null)
  const [nuovo, setNuovo] = useState<DaAggiungere | null>(null)
  const [scelto, setScelto] = useState<Appunto | null>(null)
  const [errore, setErrore] = useState('') // del server
  const [erroreLibri, setErroreLibri] = useState('')
  const [erroreEsempio, setErroreEsempio] = useState('')
  const [trascina, setTrascina] = useState(false)
  const [arrivaEsempio, setArrivaEsempio] = useState(false) // si sta scaricando: un secondo tocco non vale
  const sceltaFile = useRef<HTMLInputElement>(null)

  const carica = useCallback(async () => {
    // i libri stanno qui: si vedono subito, anche se il server dorme
    try {
      setLibri(await elencaLibri(utente.id))
    } catch {
      setLibri([])
      setErroreLibri(NIENTE_ARCHIVIO)
    }
    try {
      setDocumenti(await leggiDocumenti())
      setErrore('')
    } catch (guasto) {
      setErrore(messaggioLibro(guasto))
    }
  }, [utente.id])

  useEffect(() => {
    const primo = setTimeout(carica, 0)
    return () => clearTimeout(primo)
  }, [carica])

  function aggiungi(file: File | undefined) {
    if (file !== undefined) {
      setNuovo({ file })
    }
  }

  /** Per chi non ha un PDF a portata di mano: la lettura della demo, aggiunta come se l'avesse scelta. */
  async function provaEsempio() {
    if (arrivaEsempio) {
      return
    }
    setArrivaEsempio(true)
    setErroreEsempio('')
    try {
      const risposta = await fetch('/esempio/camus.pdf')
      if (!risposta.ok) {
        throw new ErroreLibro(NIENTE_ESEMPIO)
      }
      const pezzi = await risposta.blob()
      aggiungi(new File([pezzi], 'Camus and the Absurd.pdf', { type: 'application/pdf' }))
    } catch (guasto) {
      setErroreEsempio(messaggioLibro(guasto))
    }
    setArrivaEsempio(false)
  }

  function tocca(appunto: Appunto) {
    const { libro, documento } = appunto
    if (documento !== null && !documento.pronto) {
      if (libro !== null) {
        setNuovo({ libro, mandate: documento.pagine })
      } else {
        setScelto(appunto) // il file non c'è più: si può solo togliere
      }
      return
    }
    apri(appunto.id, null)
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

  /** Da una citazione degli attrezzi di studio: il documento si apre a quella pagina. */
  function apriPagina(idDocumento: string, pagina: number) {
    apri(idDocumento, { pagina, frase: '', volta: Date.now() })
  }

  const qui = abbina(libri ?? [], documenti ?? []).filter((appunto) => appunto.idAula === aula.id)
  // solo quando si sa che non c'è già: se il server non ha ancora risposto si creerebbe un doppione
  const vuoto = libri !== null && documenti !== null && qui.length === 0
  const conEsempio = vuoto && (aula.tipo === 'solo' || dalVivo)
  const posti = conEsempio ? 2 : qui.length + 1 // il primo è quello per aggiungerne uno

  // il server può rispondere con la finestra già aperta: vale l'appunto di adesso, non quello di quando si è toccato
  let aperto = scelto
  for (const appunto of qui) {
    const stessoLibro = appunto.libro !== null && appunto.libro.id === scelto?.libro?.id
    if (appunto.id === scelto?.id || stessoLibro) {
      aperto = appunto
    }
  }

  return (
    <section className="appunti" style={{ '--posti': posti } as React.CSSProperties}>
      {!dalVivo && <PannelloStudio idAula={aula.id} apriPagina={apriPagina} />}
      <h2>{aula.tipo === 'solo' ? 'Your PDFs' : 'PDFs in this room'}</h2>
      {[errore, erroreLibri, erroreEsempio].map(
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
        {conEsempio && (
          <li className="posto">
            <div className="figura">
              <span className="volume ritratto rilegato" style={{ '--tela': TELE[0] } as React.CSSProperties}>
                <span aria-hidden="true">Camus and the Absurd</span>
              </span>
            </div>
            <div className="etichetta">
              <button className="apri nome" aria-disabled={arrivaEsempio} onClick={provaEsempio}>
                Try our sample
              </button>
              <span className="stato">A 10-page reading</span>
            </div>
          </li>
        )}
        {qui.map((appunto) => (
          <li className="posto" key={appunto.id}>
            <div className="figura">
              <Copertina appunto={appunto}>
                <button aria-label={'Options for ' + appunto.titolo} onClick={() => setScelto(appunto)}>
                  <Icona disegno="M5 12h.1M12 12h.1M19 12h.1" />
                </button>
              </Copertina>
            </div>
            <div className="etichetta">
              <button className="apri nome" onClick={() => tocca(appunto)}>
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
          aula={aula}
          fatto={(id) => apri(id, null)}
          chiudi={() => {
            setNuovo(null)
            carica() // può averne lasciato uno a metà
          }}
        />
      )}
      {aperto !== null && (
        <Opzioni
          appunto={aperto}
          insieme={aula.tipo !== 'solo'}
          chiudi={() => setScelto(null)}
          togli={() => togli(aperto)}
          accendi={() => {
            setScelto(null)
            setNuovo({ libro: aperto.libro! })
          }}
        />
      )}
    </section>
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
  insieme: boolean // lo vedono anche altri
  chiudi: () => void
  togli: () => Promise<void>
  accendi: () => void
}

function megabyte(byte: number): string {
  return Math.max(byte / 1_000_000, 0.1).toFixed(1) + ' MB'
}

function Opzioni({ appunto, insieme, chiudi, togli, accendi }: ProprietaOpzioni) {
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
  if (suoDelServer && !insieme) {
    cosaSparisce = 'Its highlights, your questions and what the AI made from it go too. Flashcards stay.'
  }
  if (suoDelServer && insieme) {
    cosaSparisce = 'It disappears for everyone in this room, with what the AI made. Flashcards stay.'
  }
  if (documento !== null && !suoDelServer) {
    cosaSparisce = 'Only your copy of the PDF and your highlights go. The room keeps the document.'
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
        {documento !== null && insieme && (
          <li>Everyone in this room can read it. Added by {documento.caricato_da}.</li>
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

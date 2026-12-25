// La prova dell'AI senza account, in fondo agli esempi della demo: un testo o un PDF, uno strumento, un risultato.
// Una prova per strumento per ogni rete di casa: la conta il server. Qui non si salva niente.
import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { flushSync } from 'react-dom'
import { Link } from 'react-router'
import { ErroreServer, leggiStatoAI, prova } from './api.ts'
import type { Flashcard, Mappa, Prova, Quiz, RispostaConsigliere, RispostaDocumento, Schema } from './api.ts'
import { Consiglio, InCrisi } from './Consigliere.tsx'
import { AreaLettura } from './Lettura.tsx'
import { MappaConcettuale, Mazzetto, QuizDaFare, Risposta, SchemaPunti } from './Materiali.tsx'
import type { Apri } from './Materiali.tsx'
import { CampoGiudici, Scelta, SceltaPagine } from './Pezzi.tsx'
import { AIaRiposo, ScriviDomanda } from './PezziAI.tsx'
import type { TestoPdf } from './provaPdf.ts'
import { caricaControllo, chiediGettone } from './robot.ts'
import type { StatoAI } from './statoAI.ts'
import { messaggioDi } from './testi.ts'
import './ProvaTua.css'

// gli stessi numeri di consigliere.py: il sito li dice prima che uno ci sbatta contro
const MASSIMO_PAGINE = 10
const MASSIMO_LETTERE = 50_000
const POCHE_LETTERE = 200 // con meno l'AI non ha su cosa lavorare, e la prova andrebbe sprecata
const RIPROVA = 5000 // millisecondi, mentre il server si sveglia

interface Voce {
  valore: string
  testo: string
}

const CONSIGLIERE = { valore: 'consigliere', testo: 'Ask the study coach' }

// come si chiama nei pulsanti quello che l'AI prepara
const NOMI: Record<string, string> = {
  mappa: 'concept map',
  schema: 'outline',
  flashcard: 'flashcards',
  quiz: 'quiz',
}

/** `voci` sono gli strumenti degli esempi: qui se ne aggiunge uno. */
export function ProvaTua({ voci }: { voci: Voce[] }) {
  const [aperto, setAperto] = useState(false)
  const [stato, setStato] = useState<StatoAI | null>(null) // null = il server non ha ancora risposto
  const riquadro = useRef<HTMLElement>(null)

  useEffect(() => {
    let uscito = false
    async function chiedi() {
      while (!uscito) {
        try {
          setStato(await leggiStatoAI())
          return
        } catch {
          if (!aperto) {
            return // nessuno sta aspettando: si richiede quando apre il riquadro
          }
          await new Promise((passata) => setTimeout(passata, RIPROVA))
        }
      }
    }
    chiedi()
    return () => {
      uscito = true
    }
  }, [aperto])

  function apri() {
    flushSync(() => setAperto(true))
    // il pulsante non c'è più: chi usa la tastiera riparte dalla prima scelta
    riquadro.current!.querySelector('input')!.focus()
  }

  if (stato !== null && !stato.accesa) {
    return (
      <section className="banco prova-tua" id="your-notes">
        <h2>
          Try it on your own notes <span className="bandierina">Coming soon</span>
        </h2>
        <p>
          You'll paste your notes here, or pick a PDF, and get a map, a quiz or an answer made from them, with
          no account. Until it opens, <a href="#materials">the examples above</a> show exactly what comes out.
        </p>
      </section>
    )
  }

  return (
    <section className="banco prova-tua" id="your-notes" ref={riquadro}>
      <h2>Try it on your own notes</h2>
      <p>
        Paste some text or pick a PDF, and the AI works on it. No account needed. This demo runs on free AI,
        so you get <strong>one try of each tool</strong>, shared by everyone on your home network.
      </p>
      {!aperto && (
        <button className="bottone sole" onClick={apri}>
          Try it now
        </button>
      )}
      {aperto && (
        <Modulo voci={voci} stato={stato} spegni={() => setStato({ accesa: false, quota_finita: false })} />
      )}
    </section>
  )
}

/** Un risultato, già pronto da mostrare. */
interface Fatto {
  vista: ReactNode
  pericolo: boolean // chi ha scritto di stare male può scrivere ancora, e non gli si propone un account
}

interface PdfScelto {
  file: File
  totale: number // pagine
  da: number
  a: number
}

function Modulo({ voci, stato, spegni }: { voci: Voce[]; stato: StatoAI | null; spegni: () => void }) {
  const strumenti = [...voci, CONSIGLIERE]
  const [quale, setQuale] = useState(voci[0].valore)
  const [testo, setTesto] = useState('')
  const [pdf, setPdf] = useState<PdfScelto | null>(null) // se c'è vale lui, non il testo
  const [domanda, setDomanda] = useState('')
  const [codiceGiudici, setCodiceGiudici] = useState('')
  const [passo, setPasso] = useState('') // cosa sta succedendo, vuoto = niente
  const [errore, setErrore] = useState<{ codice: string; messaggio: string } | null>(null)
  const [fatti, setFatti] = useState<Record<string, Fatto>>({}) // uno per strumento
  const campo = useRef<HTMLTextAreaElement>(null)
  const sceltaFile = useRef<HTMLInputElement>(null)
  const casella = useRef<HTMLDivElement>(null)
  const avviso = useRef<HTMLDivElement>(null)
  const risultato = useRef<HTMLDivElement>(null)

  const sveglio = stato !== null
  useEffect(() => {
    if (sveglio) {
      caricaControllo().catch(() => {}) // se non arriva lo dirà il pulsante
    }
  }, [sveglio])

  // il risultato appena arrivato si legge dall'inizio, anche con un lettore di schermo
  useEffect(() => {
    risultato.current?.focus({ preventScroll: true })
    risultato.current?.scrollIntoView()
  }, [fatti])

  // sul telefono l'errore può finire sotto al bordo
  useEffect(() => {
    avviso.current?.scrollIntoView({ block: 'nearest' })
  }, [errore])

  function guasto(problema: unknown) {
    const codice = problema instanceof ErroreServer ? problema.codice : ''
    if (codice === 'ai_spenta') {
      spegni()
    }
    setErrore({ codice, messaggio: messaggioDi(problema) })
  }

  async function scegliPdf(file: File | undefined) {
    if (file === undefined) {
      return
    }
    setErrore(null)
    setPasso('Opening your PDF…')
    try {
      const { contaPagine } = await import('./provaPdf.ts')
      const totale = await contaPagine(file)
      setPdf({ file, totale, da: 1, a: Math.min(totale, MASSIMO_PAGINE) })
    } catch (problema) {
      guasto(problema)
    }
    setPasso('')
  }

  /** Il testo da mandare. Quello che non va si dice qui, prima di consumare la prova. */
  async function raccogli(): Promise<TestoPdf> {
    if (quale === 'consigliere') {
      return { pagine: [], figure: 0 }
    }
    let raccolto: TestoPdf = { pagine: [testo], figure: 0 }
    if (pdf !== null) {
      setPasso('Reading your PDF…')
      const { leggiPagine } = await import('./provaPdf.ts')
      raccolto = await leggiPagine(pdf.file, pdf.da, pdf.a)
    }
    const lettere = raccolto.pagine.join('').length
    const piene = raccolto.pagine.join('').trim().length
    if (pdf === null && piene === 0) {
      throw new ErroreServer('documento_vuoto', 'Paste your notes first, or choose a PDF.')
    }
    if (piene < POCHE_LETTERE && raccolto.figure > 0) {
      throw new ErroreServer(
        'documento_vuoto',
        "These pages are pictures, so there's no text to read here. Try a PDF where you can select the words, " +
          'or paste the text. With an account the AI reads scanned pages too.',
      )
    }
    if (piene < POCHE_LETTERE) {
      throw new ErroreServer(
        'documento_vuoto',
        "That's too short for the AI to work on. Give it at least a few sentences.",
      )
    }
    if (lettere > MASSIMO_LETTERE) {
      throw new ErroreServer(
        'documento_lungo',
        `This has ${lettere.toLocaleString('en-US')} characters and the demo takes up to ` +
          `${MASSIMO_LETTERE.toLocaleString('en-US')}. Try a shorter part.`,
      )
    }
    return raccolto
  }

  async function parti() {
    setErrore(null)
    try {
      const { pagine, figure } = await raccogli()
      setPasso("Checking that you're human… If a box shows up, tick it.")
      const gettone = await chiediGettone(casella.current!)
      setPasso('Working on it… It takes a few seconds, sometimes a minute.')
      const dati = {
        pagine,
        domanda: domanda.trim(),
        controllo_robot: gettone,
        codice_giudici: codiceGiudici.trim(),
      }
      const fatto = await chiediAllAI(quale, dati, pdf?.da ?? 1, daDoveViene(pdf))
      const vista = (
        <>
          {figure > 0 && (
            <p className="aiuto">
              {figure === 1 ? '1 of these pages is a picture' : figure + ' of these pages are pictures'}, so
              we skipped {figure === 1 ? 'it' : 'them'}.
            </p>
          )}
          <AreaLettura key={gettone} titolo={strumenti.find((voce) => voce.valore === quale)!.testo}>
            {fatto.vista}
          </AreaLettura>
        </>
      )
      setFatti({ ...fatti, [quale]: { vista, pericolo: fatto.pericolo } })
      setDomanda('')
    } catch (problema) {
      guasto(problema)
    }
    setPasso('')
    setQuale(quale) // se intanto guardava un altro strumento, torna su quello che aspettava
  }

  /** Dove porta "Page 3": nel PDF, o alla frase nel testo incollato. */
  function daDoveViene(scelto: PdfScelto | null): Apri {
    if (scelto !== null) {
      return (pagina) => {
        window.open(URL.createObjectURL(scelto.file) + '#page=' + pagina, '_blank', 'noopener')
      }
    }
    return (_pagina, frase = '') => {
      flushSync(() => setPdf(null)) // se intanto ha scelto un PDF, il testo torna in vista
      const inizio = conSpazi(campo.current!.value).indexOf(conSpazi(frase))
      campo.current!.focus()
      if (inizio !== -1) {
        campo.current!.setSelectionRange(inizio, inizio + frase.length)
      }
    }
  }

  const conDomanda = quale === 'domanda' || quale === 'consigliere'
  const pagineGiuste =
    pdf === null || (pdf.da >= 1 && pdf.a >= pdf.da && pdf.a <= pdf.totale && pdf.a - pdf.da < MASSIMO_PAGINE)
  const fermo = passo !== '' || !sveglio
  // i giudici non hanno limiti: con il codice si può rifare
  const fatto = fatti[quale]
  const finita = fatto !== undefined && !fatto.pericolo && codiceGiudici.trim() === ''

  return (
    <>
      <Scelta
        titolo="What should the AI do?"
        nome="strumento"
        voci={strumenti}
        scelto={quale}
        cambia={(nuovo) => {
          setQuale(nuovo)
          setErrore(null)
        }}
      />
      <div className="modulo-prova">
        {quale !== 'consigliere' && (
          <div className="materiale">
            {pdf === null && (
              <label className="campo">
                <span>Your notes</span>
                <textarea
                  ref={campo}
                  rows={7}
                  placeholder="Paste a chapter, an article or your own notes"
                  value={testo}
                  onChange={(evento) => setTesto(evento.target.value)}
                />
              </label>
            )}
            {pdf !== null && (
              <>
                <p className="nome-pdf">
                  <strong>{pdf.file.name}</strong>
                </p>
                {pdf.totale > 1 && (
                  <SceltaPagine
                    da={pdf.da}
                    a={pdf.a}
                    totale={pdf.totale}
                    setDa={(da) => setPdf({ ...pdf, da })}
                    setA={(a) => setPdf({ ...pdf, a })}
                  >
                    {!pagineGiuste && (
                      <p className="aiuto" role="status">
                        Pick between 1 and {MASSIMO_PAGINE} pages.
                      </p>
                    )}
                  </SceltaPagine>
                )}
              </>
            )}
            <div className="fila">
              <button
                className="bottone chiaro piccolo"
                disabled={passo !== ''}
                onClick={() => sceltaFile.current!.click()}
              >
                {pdf === null ? 'Choose a PDF instead' : 'Choose another PDF'}
              </button>
              {pdf !== null && (
                <button className="link" onClick={() => setPdf(null)}>
                  Paste text instead
                </button>
              )}
              <input
                ref={sceltaFile}
                type="file"
                accept="application/pdf,.pdf"
                hidden
                onChange={(evento) => {
                  scegliPdf(evento.target.files?.[0])
                  evento.target.value = '' // così si può riscegliere lo stesso file
                }}
              />
            </div>
          </div>
        )}

        {conDomanda && !finita && (
          <ScriviDomanda
            testo={domanda}
            cambia={setDomanda}
            manda={parti}
            ferma={fermo || !pagineGiuste}
            esempio={
              quale === 'domanda'
                ? 'What do you want to know?'
                : 'I have a test in three days. Where do I start?'
            }
          >
            You get one question here, so pick a good one.
          </ScriviDomanda>
        )}
        {!conDomanda && !finita && (
          <button className="bottone sole" disabled={fermo || !pagineGiuste} onClick={parti}>
            Make my {NOMI[quale]}
          </button>
        )}
        {finita && (
          <p>
            That was your free try of this tool. Pick another one, or{' '}
            <Link to="/join">create a free account</Link> to keep going.
          </p>
        )}
        <div className="casella-robot" ref={casella} />
        <p role="status" className="passo-prova">
          {passo}
          {!sveglio &&
            'Our server is waking up. It takes about a minute: get your notes ready, and the button turns on by itself.'}
          {passo === '' && fatto !== undefined && (
            <span className="nascosto">Done. The result is below.</span>
          )}
        </p>
        <AIaRiposo stato={stato} intanto="" />
        {errore !== null && (
          <div className="non-va" ref={avviso}>
            <p className="errore" role="alert">
              {errore.messaggio}
            </p>
            <div className="fila">
              {errore.codice === 'limite_raggiunto' && (
                <Link className="bottone piccolo" to="/join">
                  Create account
                </Link>
              )}
              <a href="#materials">See the ready-made examples</a>
            </div>
          </div>
        )}

        {quale === 'consigliere' && <InCrisi />}
        <p className="aiuto">
          PDFs are read in your browser. Only the text goes to our server and to Cloudflare, which runs the
          AI, and we don't save it. <Link to="/privacy">Privacy</Link>
        </p>
        <CampoGiudici valore={codiceGiudici} cambia={setCodiceGiudici} />
      </div>
      {fatto !== undefined && (
        <div className="esempio" ref={risultato} key={quale} tabIndex={-1}>
          {fatto.vista}
        </div>
      )}
    </>
  )
}

/** Manda la richiesta e veste la risposta con gli stessi pezzi degli esempi e dell'app. */
async function chiediAllAI(quale: string, dati: Prova, primaPagina: number, apri: Apri): Promise<Fatto> {
  if (quale === 'consigliere') {
    const risposta = await prova<RispostaConsigliere>(quale, dati)
    const vista = <Consiglio detto={{ domanda: dati.domanda!, risposta }} />
    return { vista, pericolo: risposta.pericolo }
  }
  if (quale === 'domanda') {
    const risposta = conPagineVere(await prova<RispostaDocumento>(quale, dati), primaPagina)
    const vista = <Risposta domanda={dati.domanda!} risposta={risposta} apri={apri} />
    return { vista, pericolo: risposta.pericolo === true }
  }
  let vista: ReactNode
  if (quale === 'mappa') {
    const mappa = conPagineVere(await prova<Mappa>(quale, dati), primaPagina)
    vista = <MappaConcettuale mappa={mappa} apri={apri} />
  } else if (quale === 'schema') {
    const schema = conPagineVere(await prova<Schema>(quale, dati), primaPagina)
    vista = <SchemaPunti schema={schema} apri={apri} />
  } else if (quale === 'flashcard') {
    const flashcard = conPagineVere(await prova<Flashcard>(quale, dati), primaPagina)
    vista = <Mazzetto flashcard={flashcard} apri={apri} />
  } else {
    const quiz = conPagineVere(await prova<Quiz>(quale, dati), primaPagina)
    vista = <QuizDaFare quiz={quiz} apri={apri} />
  }
  return { vista, pericolo: false }
}

/** Il server conta da 1 le pagine che riceve. Se si parte da pagina 21, la sua prima è la 21 del PDF. */
function conPagineVere<Dato>(dato: Dato, primaPagina: number): Dato {
  return JSON.parse(JSON.stringify(dato), (chiave, valore) => {
    if (chiave === 'pagina' && valore !== null) {
      return valore + primaPagina - 1
    }
    return valore
  })
}

/** Gli a capo diventano spazi, uno per uno: la frase si ritrova anche se nel testo va a capo. */
function conSpazi(testo: string): string {
  return testo.replace(/\s/g, ' ')
}

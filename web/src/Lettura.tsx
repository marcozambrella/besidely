// Gli aiuti per leggere. PannelloLettura cambia spazi, sfondo, carattere e voce; AreaLettura va intorno a qualunque
// testo da studiare (risposte, schemi, quiz, appunti), lo mostra come scelto nel pannello e lo legge ad alta voce.
import { useEffect, useId, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { INIZIALI, SFONDI, TESTO_LARGO, usePreferenze } from './preferenze.ts'
import type { Preferenze } from './preferenze.ts'
import { useLettore } from './voce.ts'
import './Lettura.css'

// ---------- Il pannello ----------

type ConNumero = 'misura' | 'lettere' | 'parole' | 'interlinea' | 'larghezza' | 'velocita'

/** Un cursore con il nome e il valore scritti accanto. */
function Cursore(props: { nome: string; quale: ConNumero; minimo: number; massimo: number; passo: number }) {
  const { preferenze, preferisci } = usePreferenze()
  const valore = preferenze[props.quale]
  let scritto = Math.round(valore * 100) + '%'
  if (props.quale === 'larghezza') {
    scritto = valore + ' letters'
  }
  return (
    <label className="cursore">
      <span>{props.nome}</span>
      {/* fuori dal nome del cursore: chi ascolta la pagina lo sente già come valore */}
      <span aria-hidden="true">{scritto}</span>
      <input
        type="range"
        min={props.minimo}
        max={props.massimo}
        step={props.passo}
        value={valore}
        aria-valuetext={scritto}
        onChange={(evento) => preferisci({ [props.quale]: Number(evento.target.value) })}
      />
    </label>
  )
}

const CARATTERI = [
  { id: 'normale', nome: 'Besidely' },
  { id: 'sans', nome: 'Sans serif' },
  { id: 'serif', nome: 'Serif' },
  { id: 'mono', nome: 'Monospace' },
  { id: 'dislessia', nome: 'OpenDyslexic' },
]

function useVoci(): SpeechSynthesisVoice[] {
  const [voci, setVoci] = useState<SpeechSynthesisVoice[]>([])
  useEffect(() => {
    if (!('speechSynthesis' in window)) {
      return
    }
    function carica() {
      setVoci(speechSynthesis.getVoices())
    }
    carica()
    speechSynthesis.addEventListener('voiceschanged', carica) // spesso arrivano in ritardo
    return () => speechSynthesis.removeEventListener('voiceschanged', carica)
  }, [])
  return voci
}

export function PannelloLettura() {
  const { preferenze, preferisci, errore } = usePreferenze()
  const voci = useVoci()
  const gruppo = useId() // sulla stessa pagina di pannelli possono essercene due

  function ricomincia() {
    // queste non sono scelte di lettura: restano come sono
    const { tema, calma, filtro, suoni } = preferenze
    preferisci({ ...INIZIALI, tema, calma, filtro, suoni })
  }

  return (
    <div className="pannello-lettura">
      {errore !== '' && (
        <p className="errore" role="alert">
          {errore}
        </p>
      )}
      <div className="fila">
        <button type="button" className="bottone piccolo" onClick={() => preferisci(TESTO_LARGO)}>
          Roomy text
        </button>
        <button type="button" className="bottone chiaro piccolo" onClick={ricomincia}>
          Reset reading
        </button>
      </div>
      <Cursore nome="Text size" quale="misura" minimo={0.8} massimo={2} passo={0.1} />
      <Cursore nome="Space between letters" quale="lettere" minimo={0} massimo={0.3} passo={0.02} />
      <Cursore nome="Space between words" quale="parole" minimo={0} massimo={1} passo={0.04} />
      <Cursore nome="Space between lines" quale="interlinea" minimo={1.4} massimo={2.6} passo={0.1} />
      <Cursore nome="Line length" quale="larghezza" minimo={25} massimo={100} passo={5} />
      <fieldset className="scelta sfondi">
        <legend>Background</legend>
        <div>
          {Object.entries(SFONDI).map(([id, sfondo]) => (
            <label key={id} style={{ color: sfondo.testo, background: sfondo.fondo }}>
              <input
                type="radio"
                name={gruppo}
                checked={preferenze.sfondo === id}
                onChange={() => preferisci({ sfondo: id as Preferenze['sfondo'] })}
              />
              {sfondo.nome}
            </label>
          ))}
        </div>
      </fieldset>
      <label className="campo">
        <span>Font, on the whole site</span>
        <select
          value={preferenze.carattere}
          onChange={(evento) => preferisci({ carattere: evento.target.value as Preferenze['carattere'] })}
        >
          {CARATTERI.map((carattere) => (
            <option key={carattere.id} value={carattere.id}>
              {carattere.nome}
            </option>
          ))}
        </select>
        <small>
          Pick the one you like best. Spacing and shorter lines usually matter more than the font.
        </small>
      </label>
      <label className="spunta">
        <input
          type="checkbox"
          checked={preferenze.righello}
          onChange={(evento) => preferisci({ righello: evento.target.checked })}
        />
        <span>
          Reading ruler
          <small>Keeps two lines clear and dims the rest. Point at a line, or scroll.</small>
        </span>
      </label>
      <Cursore nome="Reading voice speed" quale="velocita" minimo={0.5} massimo={2} passo={0.1} />
      <label className="campo">
        <span>Reading voice</span>
        <select value={preferenze.voce} onChange={(evento) => preferisci({ voce: evento.target.value })}>
          <option value="">Automatic, on this device</option>
          {voci.map((voce) => (
            <option key={voce.voiceURI} value={voce.voiceURI}>
              {voce.name} ({voce.lang}){voce.localService ? '' : ', online'}
            </option>
          ))}
        </select>
        <small>Online voices send the text they read to the company that makes your browser.</small>
      </label>
    </div>
  )
}

// ---------- L'area di lettura ----------

/** Rende inattivo tutto quello che sta intorno, fino alla schermata: chiamate e finestre restano fuori. */
function isola(area: HTMLElement): HTMLElement[] {
  const fermati: HTMLElement[] = []
  let dentro = area
  while (!dentro.matches('.scena, .stanza, dialog, body')) {
    const contenitore = dentro.parentElement!
    for (const vicino of contenitore.children) {
      if (vicino !== dentro && vicino instanceof HTMLElement && !vicino.inert) {
        vicino.inert = true
        fermati.push(vicino)
      }
    }
    dentro = contenitore
  }
  return fermati
}

interface ProprietaArea {
  titolo: string // cosa si legge, per chi usa un lettore di schermo
  senzaOpzioni?: boolean // dove il pannello è già in vista
  children: ReactNode
}

export function AreaLettura({ titolo, senzaOpzioni = false, children }: ProprietaArea) {
  const { preferenze } = usePreferenze()
  const area = useRef<HTMLElement>(null)
  const testo = useRef<HTMLDivElement>(null)
  const voce = useLettore(testo)
  const [opzioni, setOpzioni] = useState(false)
  const [daSola, setDaSola] = useState(false) // la modalità concentrazione: sullo schermo resta solo il testo

  useEffect(() => {
    if (!daSola) {
      return
    }
    const fermati = isola(area.current!)
    function esci(evento: KeyboardEvent) {
      if (evento.key === 'Escape') {
        setDaSola(false)
      }
    }
    window.addEventListener('keydown', esci)
    return () => {
      window.removeEventListener('keydown', esci)
      for (const elemento of fermati) {
        elemento.inert = false
      }
    }
  }, [daSola])

  return (
    <section ref={area} className={daSola ? 'area-lettura da-sola' : 'area-lettura'} aria-label={titolo}>
      <div className="attrezzi" role="group" aria-label="Reading tools">
        {!voce.legge && (
          <button type="button" className="bottone piccolo" onClick={voce.comincia}>
            Read aloud
          </button>
        )}
        {voce.legge && (
          <>
            <button type="button" className="bottone piccolo" onClick={() => voce.setInPausa(!voce.inPausa)}>
              {voce.inPausa ? 'Resume' : 'Pause'}
            </button>
            <button
              type="button"
              className="bottone chiaro piccolo"
              onClick={() => voce.vaiA(voce.quale - 1)}
              aria-label="Previous sentence"
            >
              Back
            </button>
            <button
              type="button"
              className="bottone chiaro piccolo"
              onClick={() => voce.vaiA(voce.quale + 1)}
              aria-label="Next sentence"
            >
              Next
            </button>
            <button type="button" className="bottone chiaro piccolo" onClick={voce.smetti}>
              Stop
            </button>
          </>
        )}
        {!senzaOpzioni && (
          <button
            type="button"
            className="bottone chiaro piccolo"
            aria-expanded={opzioni}
            onClick={() => setOpzioni(!opzioni)}
          >
            Reading options
          </button>
        )}
        <button
          type="button"
          className="bottone chiaro piccolo"
          aria-pressed={daSola}
          onClick={() => setDaSola(!daSola)}
        >
          {daSola ? 'Leave focus' : 'Focus'}
        </button>
      </div>
      {voce.errore !== '' && (
        <p className="errore" role="alert">
          {voce.errore}
        </p>
      )}
      {opzioni && <PannelloLettura />}
      <div className="lettura">
        <div className="lettura-testo" ref={testo}>
          {children}
        </div>
        {preferenze.righello && <Righello />}
      </div>
    </section>
  )
}

/**
 * Due righe chiare e il resto più scuro. Sta fermo dove la persona ha indicato l'ultima volta: con le frecce o con
 * la rotella è il testo a scorrerci sotto, quindi si usa anche senza mouse.
 */
export function Righello() {
  const riga = useRef<HTMLDivElement>(null)

  useEffect(() => {
    let altezza = window.innerHeight * 0.45
    function metti() {
      const foglio = riga.current!.parentElement!.getBoundingClientRect()
      const y = Math.min(Math.max(altezza - foglio.top, 0), foglio.height)
      riga.current!.style.top = y + 'px'
    }
    function segui(evento: PointerEvent) {
      if (riga.current!.parentElement!.contains(evento.target as Node)) {
        altezza = evento.clientY
        metti()
      }
    }
    metti()
    window.addEventListener('pointermove', segui)
    window.addEventListener('pointerdown', segui)
    window.addEventListener('scroll', metti, true) // anche lo scorrimento di un riquadro interno
    return () => {
      window.removeEventListener('pointermove', segui)
      window.removeEventListener('pointerdown', segui)
      window.removeEventListener('scroll', metti, true)
    }
  }, [])

  return <div className="righello-lettura" ref={riga} />
}

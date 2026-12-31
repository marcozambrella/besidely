// Il giro in sei passi per chi entra la prima volta: Sid accompagna, un riflettore mostra di cosa parla.
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { cambiaUtente } from './api.ts'
import { useUtente } from './contesto.ts'
import { Fiamma } from './Pezzi.tsx'
import { Ritratto } from './Ritratto.tsx'
import './Tour.css'

interface Passo {
  pagina: string
  cerca?: string // cosa illuminare, come selettore CSS; senza, il cartellino sta in mezzo
  titolo: string
  testo: string
  fiamme?: boolean // chi è appena entrato non ne ha ancora una da illuminare: si disegnano nel cartellino
}

// l'ultimo passo lascia la persona dove si comincia a studiare
const PASSI: Passo[] = [
  {
    pagina: '/',
    cerca: '.posti [data-posto="rooms"]',
    titolo: "Hi, I'm Sid. Welcome in",
    testo:
      'Every page is a place in this building. Tap a sign and we walk in. The little house, top left, always brings you back.',
  },
  {
    pagina: '/friends',
    cerca: '.posto-libero',
    titolo: 'Friends sit on the steps',
    testo: 'Add a friend with their code. Your flame grows with every day you two study together.',
    fiamme: true,
  },
  {
    pagina: '/groups',
    cerca: '.posto-libero',
    titolo: 'Three to six people make a group',
    testo: 'A group has its own mascot, its own place to study in and its own streak.',
  },
  {
    pagina: '/profile',
    cerca: '.personaggi',
    titolo: "That's you, and that's me",
    testo:
      'Next to you, I sleep until you study ten minutes. Then I light up and grow with your streak. Change your look here, and take this tour again from Settings.',
  },
  {
    pagina: '/rooms',
    cerca: '.vano',
    titolo: 'A room for every set of friends',
    testo:
      'One is just yours. There is another for each friend and each group. A lit window means someone is in there now.',
  },
  {
    pagina: '/rooms/me',
    cerca: '.arnesi',
    titolo: 'Pick a place and a way to study',
    testo:
      'Standard is studying the way you always do. The others add a timer or a game. Further down, add a PDF and the AI makes quizzes and flashcards from it.',
  },
]

// l'esempio di fiamma: tre giorni a settimana, uno dopo l'altro
const GIORNI = [1, 2, 3]
const SETTIMANA = { obiettivo: 3, obiettivo_prossimo: 3, salva_streak: 4, libera: false }

const MARGINE = 8 // pixel di luce intorno alla cosa illuminata
const MARGINE_CARTELLINO = 32 // e tra lei, il cartellino e il bordo dello schermo

interface Luce {
  left: number
  top: number
  width: number
  height: number
}

/** Dov'è adesso la cosa da illuminare. Restituisce quella di prima se non si è mossa: così React non ridisegna. */
function guarda(elemento: Element, prima: Luce | null): Luce {
  const { left, top, width, height } = elemento.getBoundingClientRect()
  if (prima !== null && prima.left === left && prima.top === top && prima.width === width) {
    return prima
  }
  return { left, top, width, height }
}

export default function Tour() {
  const { utente, cambia } = useUtente()
  const vai = useNavigate()
  const finestra = useRef<HTMLDialogElement>(null)
  const [quale, setQuale] = useState(0)
  const [luce, setLuce] = useState<Luce | null>(null)
  const passo = PASSI[quale]
  const ultimo = quale === PASSI.length - 1

  useEffect(() => {
    finestra.current!.showModal()
  }, [])

  // la pagina può metterci un po' a comparire, e poi spostarsi: si continua a guardare finché il passo non cambia
  useEffect(() => {
    vai(passo.pagina)
    const cerca = passo.cerca
    if (cerca === undefined) {
      return
    }
    let trovato = false
    const giro = setInterval(() => {
      const elemento = document.querySelector(cerca)
      if (elemento === null) {
        return
      }
      if (!trovato) {
        // in mezzo allo schermo, se sopra o sotto resta lo spazio per il cartellino. Se no va in cima
        const spazio = (window.innerHeight - elemento.clientHeight) / 2
        const alta =
          spazio < finestra.current!.querySelector('.cartellino')!.clientHeight + MARGINE_CARTELLINO
        elemento.scrollIntoView({ block: alta ? 'start' : 'center' })
        trovato = true
      }
      setLuce((prima) => guarda(elemento, prima))
    }, 150)
    return () => clearInterval(giro)
  }, [passo, vai])

  function avanti() {
    if (ultimo) {
      finestra.current!.close() // fa scattare onClose, come il tasto Esc
    } else {
      setQuale(quale + 1)
    }
  }

  function finisci() {
    const preferenze = { ...utente.preferenze, tour: true }
    cambia({ ...utente, preferenze })
    cambiaUtente({ preferenze }).catch(() => {}) // al peggio il tour ricompare alla prossima visita
  }

  // il cartellino sta dalla parte opposta a quello che si illumina
  let lato = 'in-basso'
  let centro = window.innerWidth / 2
  if (passo.cerca === undefined) {
    lato = 'in-mezzo'
  } else if (luce !== null) {
    centro = luce.left + luce.width / 2
    if (luce.top + luce.height / 2 > window.innerHeight / 2) {
      lato = 'in-alto'
    }
  }

  return (
    <dialog ref={finestra} className="tour" aria-label="Tour" onClose={finisci}>
      {passo.cerca !== undefined && luce !== null && (
        <div
          className="riflettore"
          style={{
            left: luce.left - MARGINE,
            top: luce.top - MARGINE,
            width: luce.width + 2 * MARGINE,
            height: luce.height + 2 * MARGINE,
          }}
        />
      )}
      <div className={'cartellino ' + lato} style={{ '--centro': centro + 'px' } as React.CSSProperties}>
        <Ritratto soggetto={{ sid: 4 }} nome="Sid" />
        <div>
          <div aria-live="polite">
            <h2>{passo.titolo}</h2>
            <p>{passo.testo}</p>
            {passo.fiamme === true && (
              <div className="fiamme">
                {GIORNI.map((fatti) => (
                  <Fiamma key={fatti} streak={fatti} settimana={{ ...SETTIMANA, fatti }} alta={64} />
                ))}
              </div>
            )}
          </div>
          <div className="fila">
            <button className="bottone" onClick={avanti}>
              {ultimo ? 'Done' : 'Next'}
            </button>
            {quale > 0 && (
              <button className="bottone chiaro" onClick={() => setQuale(quale - 1)}>
                Back
              </button>
            )}
            {!ultimo && (
              <button className="link" onClick={() => finestra.current!.close()}>
                Skip the tour
              </button>
            )}
            <span className="conto">
              {quale + 1} of {PASSI.length}
            </span>
          </div>
        </div>
      </div>
    </dialog>
  )
}

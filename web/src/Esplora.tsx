// Tutta l'app in una pagina: ogni funzione è una porta. Quelle ancora da costruire sono chiuse, con un cartello.
import { useNavigate } from 'react-router'
import { useUtente } from './contesto.ts'
import { Icona, Scena } from './Pezzi.tsx'
import './Esplora.css'

interface Porta {
  nome: string
  testo: string
  colore: string
  disegno: string // l'icona sull'anta
  indirizzo?: string // quando la pagina esiste
}

const PORTE: Porta[] = [
  {
    nome: 'Study room',
    testo: 'Talk, draw and share your screen while you work.',
    colore: '#BC6350',
    disegno: 'M3 5h18v11H3zM8 20h8M12 16v4',
    indirizzo: '/room',
  },
  {
    nome: 'Friends',
    testo: "See who's studying and keep a streak for two.",
    colore: '#2F6166',
    disegno:
      'M9 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7M2.5 20c0-4 3-6 6.5-6s6.5 2 6.5 6M16 4.5a3.5 3.5 0 0 1 0 6.5M18 14.5c2.3 .8 3.5 2.7 3.5 5.5',
    indirizzo: '/friends',
  },
  {
    nome: 'Groups',
    testo: '3 to 6 people, one mascot, one flame.',
    colore: '#1E4A7A',
    disegno: 'M5 21V4M5 5c3-2 6-2 8 0s4 1.5 6 .5v9c-2 1-4 1.5-6-.5s-5-2-8 0',
    indirizzo: '/groups',
  },
  {
    nome: 'Notes',
    testo: 'Open a PDF and ask it questions.',
    colore: '#8E3B32',
    disegno: 'M6 3h8l5 5v13H6zM14 3v5h5M9 13h7M9 17h5',
    indirizzo: '/notes',
  },
  {
    nome: 'Flashcards',
    testo: 'Review a few cards a day.',
    colore: '#6C8468',
    disegno: 'M4 8h12v12H4zM8 8V4h12v12h-4',
  },
  {
    nome: 'Study coach',
    testo: 'Study advice backed by published research.',
    colore: '#7A4E57',
    disegno: 'M4 4h16v12H11l-5 4v-4H4zM8.5 10h.1M12 10h.1M15.5 10h.1',
  },
  {
    nome: 'Shop',
    testo: 'Hats, capes and posters, for the coins you earn.',
    colore: '#1F6B52',
    disegno: 'M5 8h14l1 13H4zM8.5 8a3.5 3.5 0 0 1 7 0',
    indirizzo: '/shop',
  },
  {
    nome: 'Fishing',
    testo: 'One free cast on every day you study.',
    colore: '#2B5F98',
    disegno: 'M4 12c3-5 9-6 13-1l4-3v8l-4-3c-4 5-10 4-13-1zM8.5 11h.1',
    indirizzo: '/fish',
  },
  {
    nome: 'Stats',
    testo: 'Your hours, day by day.',
    colore: '#3F5573',
    disegno: 'M5 21v-8M12 21V4M19 21v-11',
    indirizzo: '/stats',
  },
  {
    nome: 'Your look',
    testo: 'Dress your character and pick a poster.',
    colore: '#A65A38',
    disegno: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8M4.5 21c0-4.5 3.5-6.5 7.5-6.5s7.5 2 7.5 6.5',
    indirizzo: '/profile',
  },
  {
    nome: 'Easy reading',
    testo: 'Bigger text, more space, read aloud, less motion.',
    colore: '#4B6A8A',
    disegno: 'M3 6c3-1.5 6-1.5 9 0v14c-3-1.5-6-1.5-9 0zM21 6c-3-1.5-6-1.5-9 0v14c3-1.5 6-1.5 9 0z',
    indirizzo: '/profile#settings',
  },
  {
    nome: 'Demo',
    testo: '15 seconds with pretend classmates.',
    colore: '#33363D',
    disegno: 'M8 4.5l11 7.5-11 7.5z',
    indirizzo: '/demo',
  },
]

export default function Esplora() {
  const { utente, cambia } = useUtente()
  const vai = useNavigate()

  // il tour è aperto finché non risulta visto (App.tsx)
  function rifaiTour() {
    cambia({ ...utente, preferenze: { ...utente.preferenze, tour: false } })
  }

  return (
    <Scena
      luogo="salotto"
      titolo="Explore"
      classe="esplora"
      accanto={
        <button className="bottone sole" onClick={rifaiTour}>
          Take the tour
        </button>
      }
    >
      <ul className="mensola">
        {PORTE.map((porta) => (
          <li className={porta.indirizzo === undefined ? 'posto chiusa' : 'posto'} key={porta.nome}>
            <div className="figura">
              <div className="porta" style={{ '--colore': porta.colore } as React.CSSProperties}>
                <div className="anta">
                  <Icona disegno={porta.disegno} />
                </div>
                {porta.indirizzo === undefined && <span className="cartello">Soon</span>}
              </div>
            </div>
            <div className="etichetta">
              {porta.indirizzo === undefined && <strong className="nome">{porta.nome}</strong>}
              {porta.indirizzo !== undefined && (
                <button className="apri nome" onClick={() => vai(porta.indirizzo!)}>
                  {porta.nome}
                </button>
              )}
              <span className="stato">{porta.testo}</span>
            </div>
          </li>
        ))}
      </ul>
    </Scena>
  )
}

// La home: il palazzo intero, con un cartello su ogni posto. È il centro del sito: da qui si va dappertutto, e qui si
// torna. Toccando un cartello la telecamera entra nel posto e la pagina si apre.
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { leggiProgressi } from './api.ts'
import type { Progressi } from './api.ts'
import { Numero } from './Pezzi.tsx'
import { postoLasciato } from './ritorno.ts'
import { SidDiCasa } from './SidDiCasa.tsx'
import './Casa.css'

// `dove` è il nome del nodo `etichetta_...` in palazzo.glb. `destra` e `sotto` dicono dove cade guardando dalla vista
// della home, rispetto al centro: metri divisi per la distanza. Così i cartelli sono al loro posto anche prima che il 3D
// arrivi, e quando arriva non si muovono. Se il palazzo cambia vanno rifatti: prova_cartelli.mjs li confronta col file
const POSTI = [
  {
    dove: 'groups',
    indirizzo: '/groups',
    nome: 'Groups',
    testo: 'Up on the roof',
    destra: 0.0211,
    sotto: -0.1521,
  },
  {
    dove: 'rooms',
    indirizzo: '/rooms',
    nome: 'Study Rooms',
    testo: 'One for every set of friends',
    destra: -0.0212,
    sotto: -0.0376,
  },
  {
    dove: 'profile',
    indirizzo: '/profile',
    nome: 'Profile',
    testo: 'Your look, stats and settings',
    destra: -0.2819,
    sotto: 0.0268,
  },
  {
    dove: 'friends',
    indirizzo: '/friends',
    nome: 'Friends',
    testo: 'On the front steps',
    destra: -0.0809,
    sotto: 0.2343,
  },
  {
    dove: 'shop',
    indirizzo: '/shop',
    nome: 'Shop',
    testo: 'Hats, capes, posters',
    destra: 0.1029,
    sotto: 0.1612,
  },
  {
    dove: 'fishing',
    indirizzo: '/fish',
    nome: 'Fishing',
    testo: 'The pond next door',
    destra: 0.424,
    sotto: 0.2422,
  },
]

// quello che sta dentro ai posti: per chi va con la tastiera o ascolta è a un passo solo
const DENTRO = [
  { indirizzo: '/rooms/me', nome: 'Your own study room' },
  { indirizzo: '/stats', nome: 'Your stats' },
  { indirizzo: '/profile#settings', nome: 'Settings' },
]

export default function Casa() {
  const cartelli = useRef<HTMLUListElement>(null)
  const [progressi, setProgressi] = useState<Progressi | null>(null)
  useEffect(() => {
    document.title = 'Besidely'
    // chi torna con la tastiera riparte dal cartello del posto dove era
    const lasciato = cartelli.current!.querySelector<HTMLElement>(`a[href="${postoLasciato()}"]`)
    lasciato?.focus({ preventScroll: true })
    leggiProgressi()
      .then(setProgressi)
      .catch(() => {}) // senza rete Sid non c'è, e il resto funziona lo stesso
  }, [])
  return (
    <div className="scena casa">
      <header className="testata">
        <h1 className="insegna marchio">Besidely</h1>
        <nav className="scorciatoie" aria-label="Shortcuts">
          {DENTRO.map(({ indirizzo, nome }) => (
            <Link key={indirizzo} to={indirizzo}>
              {nome}
            </Link>
          ))}
        </nav>
      </header>
      <ul className="posti" ref={cartelli}>
        {POSTI.map(({ dove, indirizzo, nome, testo, destra, sotto }) => {
          // --x-shop e --y-shop ci sono solo mentre la telecamera viaggia: allora i cartelli la seguono
          const punto = {
            '--x': `var(--x-${dove}, calc(50vw + ${destra} * var(--metro)))`,
            '--y': `var(--y-${dove}, calc(50dvh + ${sotto} * var(--metro)))`,
          } as React.CSSProperties
          return (
            <li key={dove} data-posto={dove} style={punto}>
              <Link to={indirizzo}>
                <strong>{nome}</strong>
                <span className="sotto">{testo}</span>
                <Numero pagina={indirizzo} />
              </Link>
            </li>
          )
        })}
      </ul>
      {progressi !== null && <SidDiCasa progressi={progressi} />}
    </div>
  )
}

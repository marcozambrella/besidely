// La home: il palazzo intero, con un cartello su ogni posto. Toccandone uno la telecamera ci va e la pagina si apre.
import { useEffect } from 'react'
import { Link } from 'react-router'
import { Numero, Navigazione } from './Pezzi.tsx'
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
    testo: 'Your room and your stats',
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

export default function Casa() {
  useEffect(() => {
    document.title = 'Besidely'
  }, [])
  return (
    <div className="scena casa">
      <header className="testata">
        <h1 className="insegna marchio">Besidely</h1>
        <Navigazione />
      </header>
      <ul className="posti">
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
    </div>
  )
}

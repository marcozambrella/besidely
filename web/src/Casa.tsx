// La home: il palazzo intero, con un cartello su ogni posto. Toccandone uno la telecamera ci va e la pagina si apre.
import { useEffect } from 'react'
import { Link } from 'react-router'
import { Navigazione } from './Pezzi.tsx'
import './Casa.css'

// `dove` è il nome del nodo `etichetta_...` in palazzo.glb
const POSTI = [
  { dove: 'groups', indirizzo: '/groups', nome: 'Groups', testo: 'Up on the roof' },
  { dove: 'rooms', indirizzo: '/rooms', nome: 'Study Rooms', testo: 'One for every set of friends' },
  { dove: 'profile', indirizzo: '/profile', nome: 'Profile', testo: 'Your room and your stats' },
  { dove: 'friends', indirizzo: '/friends', nome: 'Friends', testo: 'On the front steps' },
  { dove: 'shop', indirizzo: '/shop', nome: 'Shop', testo: 'Hats, capes, posters' },
  { dove: 'fishing', indirizzo: '/fish', nome: 'Fishing', testo: 'The pond next door' },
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
        {POSTI.map(({ dove, indirizzo, nome, testo }) => {
          const punto = { '--x': `var(--x-${dove})`, '--y': `var(--y-${dove})` } as React.CSSProperties
          return (
            <li key={dove} data-posto={dove} style={punto}>
              <Link to={indirizzo}>
                <strong>{nome}</strong>
                <span>{testo}</span>
              </Link>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

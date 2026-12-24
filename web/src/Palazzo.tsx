// Il mondo che sta dietro a tutte le pagine: un palazzo solo, dove da una pagina all'altra si sposta la telecamera.
// Prima si vede un'immagine ferma della stessa vista; il 3D si scarica dopo, quando la pagina si può già usare.
import { Component, lazy, Suspense, useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { useLocation } from 'react-router'
import { useCalma, useStretto } from './schermo.ts'
import './Palazzo.css'

const Palazzo3D = lazy(() => import('./Palazzo3D.tsx'))

// da dove si guarda in ogni pagina: sono i nodi `vista_...` di palazzo.glb. Vale il primo indirizzo che va bene
const VISTE = [
  { inizio: '/rooms/', vista: 'aula' },
  { inizio: '/rooms', vista: 'rooms' },
  { inizio: '/friends', vista: 'friends' },
  { inizio: '/groups', vista: 'groups' },
  { inizio: '/shop', vista: 'shop' },
  { inizio: '/fish', vista: 'fishing' },
  { inizio: '/profile', vista: 'profile' },
  { inizio: '/stats', vista: 'profile' },
  { inizio: '/login', vista: 'porta' },
  { inizio: '/join', vista: 'porta' },
  { inizio: '/forgot-password', vista: 'porta' },
  { inizio: '/new-password', vista: 'porta' },
]

// dove il palazzo si spegne: la stanza dal vivo ha il suo luogo, le altre coprono tutto
const SENZA = ['/room/', '/notes/', '/demo', '/privacy']

function vistaDi(indirizzo: string): string | null {
  for (const inizio of SENZA) {
    if (indirizzo.startsWith(inizio)) {
      return null
    }
  }
  for (const { inizio, vista } of VISTE) {
    if (indirizzo.startsWith(inizio)) {
      return vista
    }
  }
  return 'home'
}

export function Palazzo() {
  const { pathname } = useLocation()
  const vista = vistaDi(pathname)
  const calma = useCalma()
  const tranquillo = useTranquillo()
  const [lento, setLento] = useState(false)
  if (vista === null) {
    return null
  }
  return (
    <div className="palazzo" aria-hidden="true">
      <Immagine vista={vista} />
      {tranquillo && !calma && !lento && (
        <Riparo>
          <Suspense fallback={null}>
            <Palazzo3D vista={vista} suLento={() => setLento(true)} />
          </Suspense>
        </Riparo>
      )}
    </div>
  )
}

/** La vista ferma. Sotto resta quella di prima, così cambiando si passa dall'una all'altra in dissolvenza. */
function Immagine({ vista }: { vista: string }) {
  const stretto = useStretto()
  const [prima, setPrima] = useState(vista)
  const formato = stretto ? '-stretta' : ''
  return (
    <>
      <img src={'/palazzo/' + prima + formato + '.webp'} alt="" />
      <img
        key={vista}
        className="nuova"
        src={'/palazzo/' + vista + formato + '.webp'}
        alt=""
        onAnimationEnd={() => setPrima(vista)}
      />
    </>
  )
}

/** Diventa vero quando la pagina ha finito di caricarsi e il browser non ha altro da fare. */
function useTranquillo(): boolean {
  const [tranquillo, setTranquillo] = useState(false)
  useEffect(() => {
    let attesa = 0
    function aspetta() {
      attesa = window.setTimeout(() => setTranquillo(true), 600)
    }
    if (document.readyState === 'complete') {
      aspetta()
    } else {
      window.addEventListener('load', aspetta)
    }
    return () => {
      window.removeEventListener('load', aspetta)
      clearTimeout(attesa)
    }
  }, [])
  return tranquillo
}

/** Senza grafica 3D, o se il modello non arriva, restano le immagini ferme. */
class Riparo extends Component<{ children: ReactNode }, { rotto: boolean }> {
  state = { rotto: false }
  static getDerivedStateFromError() {
    return { rotto: true }
  }
  render() {
    if (this.state.rotto) {
      return null
    }
    return this.props.children
  }
}

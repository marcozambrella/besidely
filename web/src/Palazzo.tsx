// Il mondo che sta dietro a tutte le pagine: un palazzo solo, dove da una pagina all'altra si sposta la telecamera.
// Prima si vede un'immagine ferma della stessa vista; il 3D si scarica dopo, quando la pagina si può già usare.
import { lazy, Suspense, useEffect, useState } from 'react'
import { useLocation } from 'react-router'
import { haAccesso, leggiAmici } from './api.ts'
import type { Amico } from './api.ts'
import { Riparo } from './Pezzi.tsx'
import { useCalma, useInPiedi, useTranquillo } from './schermo.ts'
import { useViaggio } from './viaggio.ts'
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

const OGNI_MINUTO = 60_000
const RESTA = 700 // millisecondi ancora acceso entrando in una stanza, che gli compare sopra in dissolvenza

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

/** Gli amici che si affacciano alle finestre della home. Se il server non risponde le finestre restano vuote. */
function useAmici(inCasa: boolean): Amico[] {
  const [amici, setAmici] = useState<Amico[]>([])
  useEffect(() => {
    if (!inCasa) {
      return
    }
    function carica() {
      if (haAccesso()) {
        leggiAmici()
          .then(setAmici)
          .catch(() => {})
      }
    }
    carica()
    const giro = setInterval(carica, OGNI_MINUTO)
    return () => clearInterval(giro)
  }, [inCasa])
  return amici
}

/** La vista di adesso. Dove il palazzo si spegne, per un attimo resta quella di prima. */
function useVista(indirizzo: string): string | null {
  const adesso = vistaDi(indirizzo)
  const [prima, setPrima] = useState(adesso)
  useEffect(() => {
    if (adesso !== null) {
      setPrima(adesso)
      return
    }
    const attesa = setTimeout(() => setPrima(null), RESTA)
    return () => clearTimeout(attesa)
  }, [adesso])
  if (adesso !== null) {
    return adesso
  }
  return prima
}

export function Palazzo() {
  const { pathname } = useLocation()
  const vista = useVista(pathname)
  const calma = useCalma()
  const tranquillo = useTranquillo()
  const [lento, setLento] = useState(false)
  const subito = useViaggio(vista)
  const amici = useAmici(vista === 'home')
  if (vista === null) {
    return null
  }
  return (
    <div className="palazzo" aria-hidden="true">
      <Immagine vista={vista} />
      {tranquillo && !calma && !lento && (
        <Riparo>
          <Suspense fallback={null}>
            <Palazzo3D vista={vista} amici={amici} subito={subito} suLento={() => setLento(true)} />
          </Suspense>
        </Riparo>
      )}
    </div>
  )
}

/** La vista ferma. Sotto resta quella di prima, così cambiando si passa dall'una all'altra in dissolvenza. */
function Immagine({ vista }: { vista: string }) {
  const inPiedi = useInPiedi()
  const [prima, setPrima] = useState(vista)
  const formato = inPiedi ? '-stretta' : ''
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

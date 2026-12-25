// La foto di un personaggio, da mettere negli elenchi e nelle finestre.
import { Component, lazy, Suspense } from 'react'
import type { ReactNode } from 'react'
import { consegnaFoto, useFoto, useProssimo } from './foto.ts'
import type { Soggetto } from './foto.ts'

const Studio = lazy(() => import('./Studio.tsx'))

/** `nome` serve solo se la foto non si può fare: al suo posto c'è l'iniziale. */
export function Ritratto({ soggetto, nome }: { soggetto: Soggetto; nome: string }) {
  const indirizzo = useFoto(soggetto)
  if (indirizzo === undefined) {
    return <span className="ritratto" />
  }
  if (indirizzo === '') {
    return (
      <span className="ritratto vuoto" aria-hidden="true">
        {nome.slice(0, 1).toUpperCase()}
      </span>
    )
  }
  return <img className="ritratto" src={indirizzo} alt="" />
}

/** Se un modello non si carica, o il browser non ha la grafica 3D, si va avanti senza quella foto. */
class Riparo extends Component<{ chiave: string; children: ReactNode }, { rotto: boolean }> {
  state = { rotto: false }
  static getDerivedStateFromError() {
    return { rotto: true }
  }
  componentDidCatch() {
    consegnaFoto(this.props.chiave, null)
  }
  componentDidUpdate(prima: { chiave: string }) {
    if (this.state.rotto && prima.chiave !== this.props.chiave) {
      this.setState({ rotto: false }) // si prova con il prossimo: senza, dopo il primo guasto non arrivava più nessuno
    }
  }
  render() {
    if (this.state.rotto) {
      return null
    }
    return this.props.children
  }
}

/** Sta una volta sola, in App.tsx. Lo studio esiste solo finché c'è qualcuno da fotografare. */
export function Fotografo() {
  const chiave = useProssimo()
  if (chiave === undefined) {
    return null
  }
  return (
    <Riparo chiave={chiave}>
      <Suspense fallback={null}>
        <Studio chiave={chiave} />
      </Suspense>
    </Riparo>
  )
}

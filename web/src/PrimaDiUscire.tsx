// Cosa succede andando via da una pagina: Esc porta alla home, e se c'è qualcosa da perdere prima si chiede.
import { useEffect, useLayoutEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router'
import { Finestra } from './Pezzi.tsx'
import { CASA, chiediPrima, mostraDomandeCon, segnaPagina, tornaDa } from './ritorno.ts'
import type { Domanda } from './ritorno.ts'

/** Chi scrive, o ha una finestra aperta, con Esc vuole un'altra cosa. */
function occupato(dove: EventTarget | null): boolean {
  if (document.querySelector('dialog[open], [inert]') !== null) {
    return true
  }
  return dove instanceof Element && dove.closest('input, textarea, select, [contenteditable]') !== null
}

interface Chiesta {
  domanda: Domanda
  poi: () => void
}

export function PrimaDiUscire() {
  const { key } = useLocation()
  const vai = useNavigate()
  const [chiesta, setChiesta] = useState<Chiesta | null>(null)

  useLayoutEffect(segnaPagina, [key])

  useEffect(() => mostraDomandeCon((domanda, poi) => setChiesta({ domanda, poi })), [])

  useEffect(() => {
    function tasto(evento: KeyboardEvent) {
      const niente = tornaDa(window.location.pathname) === null
      if (evento.key !== 'Escape' || evento.defaultPrevented || niente || occupato(evento.target)) {
        return
      }
      evento.preventDefault() // se no lo stesso Esc chiude subito la finestra che chiede
      const aCasa = () => vai(CASA, { replace: true })
      if (!chiediPrima(aCasa)) {
        aCasa()
      }
    }
    window.addEventListener('keydown', tasto)
    return () => window.removeEventListener('keydown', tasto)
  }, [vai])

  if (chiesta === null) {
    return null
  }
  const { domanda, poi } = chiesta
  const chiudi = () => setChiesta(null)
  return (
    <Finestra titolo={domanda.titolo} chiudi={chiudi}>
      <p>{domanda.testo}</p>
      <div className="fila">
        <button className="bottone" onClick={chiudi}>
          {domanda.resta}
        </button>
        <button
          className="bottone chiaro"
          onClick={() => {
            chiudi()
            poi()
          }}
        >
          {domanda.esci}
        </button>
      </div>
    </Finestra>
  )
}

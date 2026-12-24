// Gli amici che mi stanno chiamando, sopra a qualunque pagina. Si mette una volta sola, accanto alle pagine.
import { useEffect, useRef } from 'react'
import { Ritratto } from './Ritratto.tsx'
import { suona, useInviti } from './chiamate.ts'
import { NOMI_MODALITA } from './modalita.ts'
import './ChiamateInArrivo.css'

const NOTE_SQUILLO = [523, 659, 784] // hertz
const PAUSA_SQUILLO = 3000 // millisecondi

export function ChiamateInArrivo({ suAccetta }: { suAccetta: (codice: string) => void }) {
  const { inviti, accetta, rifiuta } = useInviti(true)
  const squilla = inviti.length > 0
  const finestra = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    if (!squilla) {
      return
    }
    const aperta = finestra.current!
    if (document.querySelector('dialog:modal') === null) {
      // aprendosi la finestra si prende il fuoco: si rimette dov'era, così chi sta scrivendo non risponde per sbaglio
      const prima = document.activeElement as HTMLElement
      aperta.show()
      if (prima === document.body) {
        ;(document.activeElement as HTMLElement).blur()
      } else {
        prima.focus()
      }
    } else {
      aperta.showModal() // con un'altra finestra aperta è l'unico modo per restare toccabile
    }
    suona(NOTE_SQUILLO)
    const squillo = setInterval(() => suona(NOTE_SQUILLO), PAUSA_SQUILLO)
    return () => {
      clearInterval(squillo)
      aperta.close()
    }
  }, [squilla])

  return (
    <dialog
      ref={finestra}
      className="chiamate"
      aria-label="Incoming calls"
      onCancel={(evento) => {
        evento.preventDefault()
        for (const invito of inviti) {
          rifiuta(invito.codice)
        }
      }}
    >
      <div role="alert">
        {inviti.map((invito) => (
          <div key={invito.codice} className="cartellino">
            <Ritratto soggetto={{ avatar: invito.da.avatar }} nome={invito.da.soprannome} />
            <div>
              <p>
                <strong>{invito.da.soprannome} is calling you</strong>
              </p>
              <p>
                {invito.nome}, {NOMI_MODALITA[invito.modalita]}
              </p>
            </div>
            <div className="fila">
              <button
                type="button"
                className="bottone sole"
                onClick={() => {
                  accetta(invito.codice)
                  suAccetta(invito.codice)
                }}
              >
                Join
              </button>
              <button type="button" className="bottone chiaro" onClick={() => rifiuta(invito.codice)}>
                Not now
              </button>
            </div>
          </div>
        ))}
      </div>
    </dialog>
  )
}

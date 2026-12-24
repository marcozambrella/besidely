// Gli oggetti che una streak ha guadagnato questo mese, su due mensole. Ogni streak ha i suoi: la mia, quella con
// ogni amico e quella di ogni gruppo. Le immagini le fa modelli3d/crea_oggetti.py.
import type { StanzaMese as Dati } from './api.ts'
import { nomeMese, nomiOggetti, OGGETTI } from './oggetti.ts'
import './StanzaMese.css'

/** `come` dice quando arriva il prossimo: cambia da una streak all'altra. */
export function StanzaMese({ titolo, stanza, come }: { titolo: string; stanza: Dati; come: string }) {
  const quanti = stanza.oggetti.length
  let testo = 'Empty so far. ' + come
  if (quanti === stanza.oggetti_totali) {
    testo = 'You found every single thing this month!'
  } else if (quanti > 0) {
    testo = 'So far: ' + nomiOggetti(stanza.oggetti) + '. ' + come
  }
  return (
    <section className="stanza-mese">
      <header>
        <h3>{titolo}</h3>
        <span>
          {quanti} of {stanza.oggetti_totali} in {nomeMese(stanza.mese)}
        </span>
      </header>
      {/* le immagini ripetono quello che dice la frase: chi ascolta la pagina sente solo quella */}
      <div className="mensole" aria-hidden="true">
        {OGGETTI.map((id) => (
          <span className={stanza.oggetti.includes(id) ? '' : 'manca'} key={id}>
            <img src={'/oggetti/' + id + '.webp'} width="112" height="112" alt="" loading="lazy" />
          </span>
        ))}
      </div>
      <p>{testo}</p>
      <p className="aiuto">Next month it starts empty again.</p>
    </section>
  )
}

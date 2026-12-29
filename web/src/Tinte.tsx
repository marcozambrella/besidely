// Una fila di colori tra cui scegliere, nel profilo

import type { Tinta } from './aspetto.ts'

export function Tinte(props: {
  titolo: string
  nome: string
  tinte: Tinta[]
  scelta: string | undefined
  cambia: (valore: string) => void
}) {
  return (
    <fieldset className="tinte">
      <legend>{props.titolo}</legend>
      <div>
        {props.tinte.map((tinta) => (
          <label key={tinta.valore} title={tinta.nome} style={{ background: tinta.colore }}>
            <input
              type="radio"
              name={props.nome}
              value={tinta.valore}
              checked={props.scelta === tinta.valore}
              onChange={() => props.cambia(tinta.valore)}
            />
            <span className="nascosto">{tinta.nome}</span>
          </label>
        ))}
      </div>
    </fieldset>
  )
}

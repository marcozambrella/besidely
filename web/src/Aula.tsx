// Le persone della stanza sedute sui cuscini, sul ripiano davanti alla foto del luogo. Riempie chi la contiene.
// Serve finché un luogo non ha il suo modello 3D: allora la scena la disegna Luogo3D.
import type { ReactNode } from 'react'
import { Classe } from './Scene3D.tsx'
import type { InClasse } from './Scene3D.tsx'
import { useStretto } from './schermo.ts'
import './Aula.css'

const DAVANTI = 3 // quanti ne stanno in prima fila su uno schermo stretto
const PASSO = 1.3 // metri tra una persona e l'altra
const PASSO_STRETTO = 1.15

/** Chi sta squillando non è ancora qui: senza avatar si vede solo il suo cuscino. */
export interface Presente extends Omit<InClasse, 'x' | 'dietro'> {
  id: string
  nome: string
  accanto?: ReactNode // sotto il nome
  dice?: string // la reazione, in un fumetto sopra la testa
}

interface Posto {
  x: number
  dietro: boolean
}

/** Uno schermo largo li tiene tutti in fila, uno stretto come in una foto di classe: metà davanti e metà dietro. */
function disponi(quanti: number, stretto: boolean): Posto[] {
  let davanti = quanti
  let passo = PASSO
  if (stretto) {
    passo = PASSO_STRETTO
    if (quanti > DAVANTI) {
      davanti = Math.ceil(quanti / 2)
    }
  }
  const posti = []
  for (let numero = 0; numero < quanti; numero++) {
    const dietro = numero >= davanti
    const inFila = dietro ? quanti - davanti : davanti
    const quale = dietro ? numero - davanti : numero
    posti.push({ x: (quale - (inFila - 1) / 2) * passo, dietro })
  }
  return posti
}

/**
 * `libero` è quello che si legge sotto l'ultimo cuscino, vuoto: manca quando la stanza è piena. Su uno schermo
 * stretto, con la prima fila al completo, si toglie: le persone resterebbero troppo piccole.
 */
export function Aula({ persone, libero }: { persone: Presente[]; libero?: ReactNode }) {
  const stretto = useStretto()
  const conLibero = libero !== undefined && !(stretto && persone.length >= DAVANTI)
  const quanti = persone.length + (conLibero ? 1 : 0)
  const posti = disponi(quanti, stretto)

  let larghezza = 3 // metri: con poche persone la scena non si stringe di più
  let altezza = 2.1
  const sedute: InClasse[] = []
  for (let numero = 0; numero < quanti; numero++) {
    const posto = posti[numero]
    larghezza = Math.max(larghezza, Math.abs(posto.x) * 2 + PASSO)
    if (posto.dietro) {
      altezza = 2.85 // sopra le teste c'è anche il nome
    }
    const persona = persone[numero]
    if (persona === undefined) {
      sedute.push({ ...posto, nome: 'libero', avatar: null })
      continue
    }
    if (persona.inMano?.cosa === 'cartello' || persona.seduto === false) {
      altezza = Math.max(altezza, 2.55) // il cartello si tiene sopra la testa
    }
    sedute.push({ ...persona, ...posto, nome: persona.id })
  }

  const misure = { '--largo': larghezza, '--alto': altezza } as React.CSSProperties
  return (
    <div className="aula" style={misure}>
      <div className="aula-tela" role="img" aria-label={'3D room with ' + elenco(persone)}>
        <Classe persone={sedute} largo={larghezza} alto={altezza} />
      </div>
      {persone.map((persona, numero) => (
        <div key={persona.id} className={classeNome(posti[numero])} style={ascissa(posti[numero])}>
          <strong>{persona.nome}</strong>
          {persona.accanto}
        </div>
      ))}
      {conLibero && (
        <div className={classeNome(posti[quanti - 1])} style={ascissa(posti[quanti - 1])}>
          {libero}
        </div>
      )}
      <div role="log" aria-label="Reactions">
        {persone.map(
          (persona, numero) =>
            persona.dice !== undefined && (
              <p key={persona.id} className="fumetto" style={ascissa(posti[numero])}>
                <span className="nascosto">{persona.nome}:</span> {persona.dice}
              </p>
            ),
        )}
      </div>
    </div>
  )
}

function elenco(persone: Presente[]): string {
  const nomi = []
  for (const persona of persone) {
    if (persona.avatar !== null) {
      nomi.push(persona.nome)
    }
  }
  return nomi.join(', ')
}

function classeNome(posto: Posto): string {
  return posto.dietro ? 'aula-nome dietro' : 'aula-nome'
}

function ascissa(posto: Posto): React.CSSProperties {
  return { '--x': posto.x, '--y': posto.dietro ? 0.85 : 0 } as React.CSSProperties
}

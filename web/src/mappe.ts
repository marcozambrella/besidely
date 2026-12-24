// Le mappe concettuali: concetti e frecce. Qui diventano un albero da disegnare, e si toglie un'idea con i suoi rami.
import type { Mappa } from './api.ts'

export interface Ramo {
  id: string
  testo: string
  pagina: number | null
  da: string | null // il concetto da cui arriva la freccia, null per chi sta all'inizio
  relazione: string
  ripetuto: boolean // il concetto ha già il suo posto altrove: qui si scrive solo il nome
  figli: Ramo[]
}

/** Da concetti e frecce a un albero: ogni concetto sta dove lo si incontra prima partendo dall'inizio. */
export function creaAlbero(mappa: Mappa): Ramo[] {
  const conFreccia = new Set<string>()
  for (const arco of mappa.archi) {
    conFreccia.add(arco.a)
  }
  // prima chi non ha frecce in arrivo; gli altri servono solo se le frecce girano in tondo
  const partenze = mappa.nodi.filter((nodo) => !conFreccia.has(nodo.id))
  for (const nodo of mappa.nodi) {
    if (conFreccia.has(nodo.id)) {
      partenze.push(nodo)
    }
  }

  const radici: Ramo[] = []
  const messi = new Set<string>()
  for (const partenza of partenze) {
    if (messi.has(partenza.id)) {
      continue
    }
    messi.add(partenza.id)
    const radice: Ramo = { ...partenza, da: null, relazione: '', ripetuto: false, figli: [] }
    radici.push(radice)
    const daVisitare = [radice]
    while (daVisitare.length > 0) {
      const ramo = daVisitare.shift()!
      for (const arco of mappa.archi) {
        const nodo = mappa.nodi.find((altro) => altro.id === arco.a)
        if (arco.da !== ramo.id || nodo === undefined) {
          continue
        }
        const figlio: Ramo = {
          ...nodo,
          da: arco.da,
          relazione: arco.relazione,
          ripetuto: messi.has(nodo.id),
          figli: [],
        }
        ramo.figli.push(figlio)
        if (!figlio.ripetuto) {
          messi.add(nodo.id)
          daVisitare.push(figlio)
        }
      }
    }
  }
  return radici
}

/** Una mappa nuova ha già l'idea da cui si parte: il suo nome. */
export function mappaNuova(nome: string): Mappa {
  return { nodi: [{ id: 'inizio', testo: nome, pagina: null }], archi: [] }
}

/** Quello che resta togliendo un'idea: se ne vanno anche i rami che si raggiungevano solo passando da lei. */
export function senza(mappa: Mappa, id: string): Mappa {
  const archi = mappa.archi.filter((arco) => arco.da !== id && arco.a !== id)
  const restano: string[] = []
  for (const radice of creaAlbero(mappa)) {
    if (radice.id !== id) {
      restano.push(radice.id)
    }
  }
  // l'elenco si allunga mentre lo si percorre: da ogni idea che resta si seguono le frecce
  for (const da of restano) {
    for (const arco of archi) {
      if (arco.da === da && !restano.includes(arco.a)) {
        restano.push(arco.a)
      }
    }
  }
  return {
    nodi: mappa.nodi.filter((nodo) => restano.includes(nodo.id)),
    archi: archi.filter((arco) => restano.includes(arco.da)),
  }
}

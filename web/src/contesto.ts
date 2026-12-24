// Chi è entrato: lo tiene App.tsx, le altre schermate lo leggono da qui.
import { createContext, useContext } from 'react'
import type { Utente } from './api.ts'

interface Contesto {
  utente: Utente
  cambia: (utente: Utente) => void // dopo ogni risposta del server che riporta l'utente
  fuori: () => void // è uscito, o ha cancellato l'account
}

export const ContestoUtente = createContext<Contesto | null>(null)

export function useUtente(): Contesto {
  const contesto = useContext(ContestoUtente)
  if (contesto === null) {
    throw new Error('questa schermata va aperta solo dopo essere entrati')
  }
  return contesto
}

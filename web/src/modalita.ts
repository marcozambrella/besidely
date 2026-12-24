// I nomi delle modalità, da scrivere sempre uguali. Gli id sono quelli del contratto.
import type { Modalita } from './api.ts'

export const NOMI_MODALITA: Record<Modalita, string> = {
  sprint: 'Sprint',
  pomodoro: 'Pomodoro',
  flow: 'Flow',
  quiz_round: 'Quiz Round',
  teach_it: 'Teach It',
  flashcard_review: 'Flashcard Review',
  team_battle: 'Team Battle',
  exam_sim: 'Exam Sim',
  libera: 'Open Room',
}

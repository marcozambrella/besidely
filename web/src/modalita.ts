// Le modalità di studio: nomi e frasi, da scrivere sempre uguali. Gli id sono quelli del contratto.
import type { Modalita } from './api.ts'

/** Nell'ordine in cui si scelgono: per prima quella normale, senza una tecnica. */
export const MODALITA: Modalita[] = [
  'libera',
  'pomodoro',
  'flow',
  'sprint',
  'flashcard_review',
  'quiz_round',
  'teach_it',
  'team_battle',
  'exam_sim',
]

export const NOMI_MODALITA: Record<Modalita, string> = {
  sprint: 'Sprint',
  pomodoro: 'Pomodoro',
  flow: 'Flow',
  quiz_round: 'Quiz Round',
  teach_it: 'Teach It',
  flashcard_review: 'Flashcard Review',
  team_battle: 'Team Battle',
  exam_sim: 'Exam Sim',
  libera: 'Standard',
}

export const FRASI_MODALITA: Record<Modalita, string> = {
  libera: 'Study the way you always do. Talk, draw or keep quiet, for as long as you like.',
  pomodoro: '25 minutes of focus, 5 of break, and around again.',
  flow: 'A clock that counts up. Stop when you are done.',
  sprint: 'One short push, everyone at the same time.',
  flashcard_review: 'Think, flip the card, say how well you knew it.',
  quiz_round: 'One question each. The others answer quietly.',
  teach_it: 'Take turns explaining a topic to the others.',
  team_battle: 'Two teams, same questions.',
  exam_sim: 'Real sections with real timing.',
}

// La pagina sulla privacy. Si legge senza un account e senza aspettare il server.
// Ogni frase deve restare vera: chi cambia quello che si salva, o a chi arriva, cambia anche qui.
import { useEffect } from 'react'
import { useNavigate } from 'react-router'
import { Icona } from './Pezzi.tsx'
import './Privacy.css'

const SERVIZI = [
  {
    nome: 'Render',
    testo: 'runs the site. Everything you send us passes through it, with your IP address.',
  },
  {
    nome: 'Neon',
    testo: 'is our database. It holds everything in "What we save", plus the last 6 hours of changes.',
  },
  {
    nome: 'LiveKit',
    testo: 'runs the calls. It gets your voice, video and shared screen, your nickname and your IP address.',
  },
  {
    nome: 'Cloudflare',
    testo:
      "runs the AI. It gets the text of your study material, pictures of scanned pages and your questions. Cloudflare says it doesn't train AI on them or keep them after answering. If you try the AI without an account, it also checks that you're not a robot, using your IP address and technical details of your browser. That check loads only when you open the box to try it.",
  },
  {
    nome: 'proxycheck.io',
    testo: 'spots VPNs. It gets your IP address when you sign up, ask the study coach or try the AI demo.',
  },
]

export default function Privacy() {
  const vai = useNavigate()
  useEffect(() => {
    document.title = 'Privacy · Besidely'
  }, [])

  // chi l'ha aperta da un'altra pagina ci torna; chi è arrivato qui da un collegamento va all'inizio
  function indietro() {
    if (window.history.length > 1) {
      vai(-1)
    } else {
      vai('/')
    }
  }

  return (
    <main className="privacy">
      <button className="chiudi" aria-label="Back" onClick={indietro}>
        <Icona disegno="M15 5l-7 7 7 7" />
      </button>
      <h1>Privacy</h1>
      <p>
        Besidely is a free student project made by Marco Zambrella. You must be 16 or older to make an
        account.
      </p>
      <p className="in-breve">
        <strong>In short:</strong> no ads and no trackers. We don't record calls or save chats. You can delete
        your account yourself, at any time.
      </p>

      <h2>What we save</h2>
      <ul>
        <li>
          <strong>Your account:</strong> email, password, nickname, date of birth, school level and year, time
          zone, avatar, pictures you upload and settings. Your password is scrambled, so we can't read it. We
          keep your date of birth for the age rule and for your birthday: friends see that it's your birthday,
          never the year.
        </li>
        <li>
          <strong>Your studying:</strong> subjects, study sessions, streaks, coins, items, friends, groups and
          blocks.
        </li>
        <li>
          <strong>Your study material, if you add it for the AI:</strong> the text of the pages, not the PDF
          file, plus the maps, quizzes, flashcards, questions and answers. What you try in the demo, without
          an account, is never saved.
        </li>
        <li>
          <strong>Your network:</strong> our database never holds your IP address, only a code made from it.
          We use it to stop password guessing, block VPNs and share out the free AI. It goes away by itself,
          after 15 minutes to 30 days.
        </li>
      </ul>
      <p>
        We keep the rest until you delete it or delete your account. A live session is different: its people,
        signs and whiteboard, with any PDF pages on it, are normally deleted about 5 minutes after everyone
        leaves. Chat messages and photos you show in a session are passed on, never saved.
      </p>
      <p>
        A program on our own server checks every picture you upload for nudity. The ones it stops are not
        saved.
      </p>

      <h2>What stays in your browser</h2>
      <p>
        Your PDFs, your highlights and your notes on them stay in the browser you used. If you put a page on
        the board, that page goes to our server as a picture, and everyone in the room can see it. On a shared
        computer, other accounts don't see your PDFs in Besidely.
      </p>

      <h2>Who can see what</h2>
      <ul>
        <li>
          <strong>Friends</strong> see your nickname, avatar, banner, streak, total hours and subjects. They
          also see what Sid is wearing and whether he turned gray, when you're online, what you're studying,
          your room code and your sessions from the last 7 days. You can't hide this from a friend, but you
          can remove or block them.
        </li>
        <li>
          <strong>People in the same study room or group</strong> see each other's nickname and avatar, and
          the material added to that room.
        </li>
        <li>
          <strong>Anyone with an account and your room code</strong> can see who is in a live session and join
          it, unless the room belongs to a group.
        </li>
        <li>
          <strong>Other students</strong> never see your email, date of birth or school year.
        </li>
        <li>
          <strong>We</strong> can open the database, so we could read what is saved there, including your
          study material. Chats and calls aren't in it.
        </li>
      </ul>

      <h2>Which services get your data</h2>
      <ul>
        {SERVIZI.map((servizio) => (
          <li key={servizio.nome}>
            <strong>{servizio.nome}</strong> {servizio.testo}
          </li>
        ))}
        <li>
          <strong>The company that makes your browser</strong> gets the text you ask it to read aloud, only if
          you pick an online voice.
        </li>
      </ul>

      <h2>Deleting everything</h2>
      <p>
        Go to Profile, Settings, Delete account. Your account, sessions, friends, decks and every document you
        added, even to a group, are deleted right away. So are the PDFs and highlights in the browser you do
        it from. In other browsers they stay until you clear their data.
      </p>
      <p>A few things stay:</p>
      <ul>
        <li>Groups you created pass to another member, with their name and photo.</li>
        <li>Questions you asked about someone else's document stay, without your name.</li>
        <li>The count of your AI requests goes the next week, and Neon's history after 6 hours.</li>
      </ul>
      <p>
        Can't log in, or have a question? Write to{' '}
        <a href="mailto:marcozambrella@gmail.com">marcozambrella@gmail.com</a>.
      </p>
    </main>
  )
}

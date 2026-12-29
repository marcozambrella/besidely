// Il profilo: la persona in 3D accanto a Sid, quanto ha studiato, e a destra il cartellino.
// Nel proprio profilo il cartellino serve a cambiare aspetto, dati e impostazioni; in quello di un amico racconta.
import { lazy, Suspense, useEffect, useState } from 'react'
import type { ChangeEvent, SubmitEvent } from 'react'
import { Link, useLocation, useParams } from 'react-router'
import {
  cambiaObiettivoStreak,
  cambiaUtente,
  eliminaAccount,
  ErroreServer,
  esci,
  leggiNegozio,
  leggiProfilo,
  leggiProgressi,
} from './api.ts'
import type { Anno, Avatar, Livello, Negozio, Profilo as DatiProfilo, Settimana } from './api.ts'
import { SceltaAnno } from './Accesso.tsx'
import type { Gesto } from './Avatar3D.tsx'
import { Codice, FotoFermata, Icona, Riparo, Scelta, Scena } from './Pezzi.tsx'
import { Ritratto } from './Ritratto.tsx'
import {
  cambiaVestito,
  CAPELLI,
  coloreFelpa,
  COLORI_CAPELLI,
  COLORI_OCCHI,
  COLORI_VESTITI,
  CORPORATURE,
  FORME_VISO,
  indossa,
  indossati,
  NASI,
  OCCHI,
  PELLI,
  SCARPE,
  STATURE,
  VESTITI,
  vestitoDi,
} from './aspetto.ts'
import { InCrisi } from './Consigliere.tsx'
import { useUtente } from './contesto.ts'
import { preparaImmagine } from './immagini.ts'
import { AreaLettura, PannelloLettura } from './Lettura.tsx'
import { usePreferenze } from './preferenze.ts'
import type { Preferenze } from './preferenze.ts'
import { NON_SALVATO, useTrattieni } from './ritorno.ts'
import { giorniScritti, invitoAmico, messaggioDi, VOCI_GIORNI } from './testi.ts'
import './Poster.css'
import './Profilo.css'

const ConSid = lazy(async () => {
  const scene = await import('./Scene3D.tsx')
  return { default: scene.ConSid }
})

export default function Profilo() {
  const { id } = useParams()
  const { utente } = useUtente()
  if (id === undefined || id === utente.id) {
    return <MioProfilo />
  }
  return <ProfiloAmico id={id} key={id} />
}

// ---------- La parte uguale per tutti ----------

/** Il poster sul muro, i due personaggi e sotto i numeri. */
function Palco(props: { profilo: DatiProfilo; avatar: Avatar; banner: string; gesto: Gesto | null }) {
  const { profilo, banner } = props
  let sfondo = {}
  if (banner === 'caricato' && profilo.immagine_banner !== null) {
    sfondo = { backgroundImage: 'url(' + profilo.immagine_banner + ')' }
  } else if (banner.startsWith('data:')) {
    sfondo = { backgroundImage: 'url(' + banner + ')' }
  }
  return (
    <>
      <div className="palchetto">
        {banner !== '' && <div className={'poster ' + banner.split(':')[0]} style={sfondo} />}
        <div className="personaggi">
          <Riparo invece={<Ritratto soggetto={{ avatar: props.avatar }} nome={profilo.soprannome} />}>
            <Suspense fallback={null}>
              <ConSid avatar={props.avatar} livello={profilo.mascotte.livello} gesto={props.gesto} />
            </Suspense>
          </Riparo>
        </div>
      </div>
      <dl className="numeri">
        <div>
          <dt>Day streak</dt>
          <dd>{profilo.streak}</dd>
        </div>
        <div>
          <dt>Hours studied</dt>
          <dd>{profilo.ore}</dd>
        </div>
        <div>
          <dt>Sid feels</dt>
          <dd>{UMORI[profilo.mascotte.umore]}</dd>
        </div>
      </dl>
    </>
  )
}

const UMORI = {
  assonnato: 'Sleepy',
  sereno: 'Calm',
  contento: 'Happy',
  allegro: 'Cheerful',
  entusiasta: 'Excited',
  raggiante: 'On fire',
}

function useProfilo(id: string) {
  const [profilo, setProfilo] = useState<DatiProfilo | null>(null)
  const [errore, setErrore] = useState('')
  useEffect(() => {
    leggiProfilo(id)
      .then(setProfilo)
      .catch((guasto) => setErrore(messaggioDi(guasto)))
  }, [id])
  return { profilo, errore }
}

function ProfiloAmico({ id }: { id: string }) {
  const { profilo, errore } = useProfilo(id)
  return (
    <Scena
      luogo="profile"
      titolo={profilo?.soprannome ?? 'Profile'}
      classe="palco profilo"
      prima={
        <Link className="chiudi" to="/friends" replace aria-label="Back to friends">
          <Icona disegno="M15 5l-7 7 7 7" />
        </Link>
      }
    >
      {errore !== '' && (
        <p className="errore avviso" role="alert">
          {errore}
        </p>
      )}
      {profilo !== null && (
        <>
          <Palco profilo={profilo} avatar={profilo.avatar} banner={profilo.banner} gesto="saluta" />
          <main className="cartellino modulo">
            <h2>Studying</h2>
            {profilo.materie.length === 0 && <p>{profilo.soprannome} hasn't added any classes yet.</p>}
            <ul className="materie">
              {profilo.materie.map((materia) => (
                <li key={materia}>{materia}</li>
              ))}
            </ul>
          </main>
        </>
      )}
    </Scena>
  )
}

// ---------- Il mio ----------

type Parte = 'aspetto' | 'dati' | 'impostazioni'

const PARTI: { id: Parte; nome: string }[] = [
  { id: 'aspetto', nome: 'Look' },
  { id: 'dati', nome: 'About you' },
  { id: 'impostazioni', nome: 'Settings' },
]

function MioProfilo() {
  const { utente } = useUtente()
  const { profilo, errore } = useProfilo(utente.id)
  const [avatar, setAvatar] = useState(utente.avatar)
  const [banner, setBanner] = useState(utente.banner)
  const [gesto, setGesto] = useState<Gesto | null>(null)
  const { hash } = useLocation()
  const [parte, setParte] = useState<Parte>('aspetto')
  const [regalo, setRegalo] = useState(false)
  const [salvati, setSalvati] = useState({ avatar, banner })
  const cambiato = JSON.stringify({ avatar, banner }) !== JSON.stringify(salvati)
  useTrattieni(cambiato ? NON_SALVATO : null)

  useEffect(() => {
    // può arrivare anche a pagina già aperta
    if (hash === '#settings') {
      setParte('impostazioni')
    }
  }, [hash])

  useEffect(() => {
    leggiProgressi()
      .then((progressi) => setRegalo(progressi.regalo_compleanno))
      .catch(() => {}) // senza, manca solo l'invito ad aprirlo
  }, [])

  function festeggia() {
    setSalvati({ avatar, banner })
    setGesto('festeggia')
    setTimeout(() => setGesto(null), 1600)
  }

  return (
    <Scena
      luogo="profile"
      titolo={utente.soprannome}
      classe="palco profilo"
      accanto={
        <Link className="bottone sole" to="/stats">
          Your stats
        </Link>
      }
    >
      {errore !== '' && (
        <p className="errore avviso" role="alert">
          {errore}
        </p>
      )}
      {profilo !== null && <Palco profilo={profilo} avatar={avatar} banner={banner} gesto={gesto} />}
      <main className="cartellino modulo">
        {regalo && (
          <p className="regalo">
            Happy birthday! <Link to="/shop">Open your gift</Link>
          </p>
        )}
        <div className="parti">
          {PARTI.map((voce) => (
            <button key={voce.id} aria-pressed={parte === voce.id} onClick={() => setParte(voce.id)}>
              {voce.nome}
            </button>
          ))}
        </div>
        {parte === 'aspetto' && (
          <Aspetto
            avatar={avatar}
            banner={banner}
            prova={setAvatar}
            provaBanner={setBanner}
            salvato={festeggia}
          />
        )}
        {parte === 'dati' && <Dati />}
        {parte === 'impostazioni' && <Impostazioni />}
      </main>
    </Scena>
  )
}

// ---------- Aspetto ----------

/** Una fila di colori tra cui scegliere. */
function Tinte(props: {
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

type Tinta = { valore: string; nome: string; colore: string }

function tinteDi(tavola: Record<string, { nome: string; colore: string }>): Tinta[] {
  const tinte = []
  for (const [valore, voce] of Object.entries(tavola)) {
    tinte.push({ valore, nome: voce.nome, colore: voce.colore })
  }
  return tinte
}

function vociDi(tavola: Record<string, string>): { valore: string; testo: string }[] {
  const voci = []
  for (const [valore, testo] of Object.entries(tavola)) {
    voci.push({ valore, testo })
  }
  return voci
}

const TINTE_PELLE = tinteDi(PELLI)
const TINTE_CAPELLI = tinteDi(COLORI_CAPELLI)
const TINTE_OCCHI = tinteDi(COLORI_OCCHI)
const TINTE_VESTITI: Tinta[] = []
for (const voce of COLORI_VESTITI) {
  TINTE_VESTITI.push({ valore: voce.colore, nome: voce.nome, colore: voce.colore })
}
const VOCI_STATURA: { valore: string; testo: string }[] = []
for (const [valore, voce] of Object.entries(STATURE)) {
  VOCI_STATURA.push({ valore, testo: voce.nome })
}
const LENTIGGINI = { no: 'No', si: 'Yes' }

// Come si chiamano i colori di ogni vestito: il secondo ce l'hanno solo questi tre
const SECONDO_COLORE: Record<string, string> = {
  felpa: 'Sleeves color',
  giacca_college: 'Sleeves color',
  maglione: 'Stripes color',
}
const COLORE_SOTTO: Record<string, string> = { salopette: 'Overalls color', cardigan_e_gonna: 'Skirt color' }
const CREMA = '#F3E7D3' // maniche e righe, se non si sceglie

const NIENTE = 'niente' // la voce per togliere un accessorio o il poster

const PARTI_DEL_CORPO = [
  { posto: 'testa', titolo: 'On your head' },
  { posto: 'viso', titolo: 'Glasses' },
  { posto: 'corpo', titolo: 'Over your top' },
  { posto: 'mano', titolo: 'In your hand' },
  { posto: 'schiena', titolo: 'On your back' },
] as const

function Aspetto(props: {
  avatar: Avatar
  banner: string
  prova: (avatar: Avatar) => void
  provaBanner: (banner: string) => void
  salvato: () => void
}) {
  const { avatar, banner } = props
  const { utente, cambia } = useUtente()
  // 'caricato' è quella che sta già sul server, altrimenti è l'immagine appena scelta
  const [miaImmagine, setMiaImmagine] = useState(utente.banner === 'caricato' ? 'caricato' : '')
  const [bannerSalvato, setBannerSalvato] = useState(banner)
  const [fermata, setFermata] = useState('') // cosa dice il server se il controllo ha fermato l'immagine
  const [negozio, setNegozio] = useState<Negozio | null>(null)
  const [errore, setErrore] = useState('')
  const [invio, setInvio] = useState(false)

  useEffect(() => {
    leggiNegozio()
      .then(setNegozio)
      .catch(() => {}) // senza negozio si cambiano comunque corpo e colori
  }, [])

  function metti(modifiche: Avatar) {
    props.prova({ ...avatar, ...modifiche })
  }

  /** Quello che la persona possiede per una parte del corpo, più la voce per non mettere niente. */
  function vociPer(posto: string): { valore: string; testo: string }[] {
    const voci = [{ valore: NIENTE, testo: 'None' }]
    for (const oggetto of negozio?.oggetti ?? []) {
      const mio = oggetto.gratis || negozio!.posseduti.includes(oggetto.id)
      if (oggetto.posto === posto && mio) {
        voci.push({ valore: oggetto.id, testo: oggetto.nome })
      }
    }
    return voci
  }

  const addosso = indossati(avatar)
  const coperto = addosso.some((oggetto) => oggetto.posto === 'corpo')
  const vestito = vestitoDi(avatar)
  const poster = vociPer('banner')
  if (miaImmagine !== '') {
    poster.push({ valore: miaImmagine, testo: 'Your picture' })
  }

  function cambiaPoster(nuovo: string) {
    props.provaBanner(nuovo)
    setFermata('')
    setErrore('')
  }

  async function caricaPoster(evento: ChangeEvent<HTMLInputElement>) {
    const file = evento.target.files?.[0]
    if (file === undefined) {
      return
    }
    try {
      const immagine = await preparaImmagine(file, 1000, 500)
      setMiaImmagine(immagine)
      cambiaPoster(immagine)
    } catch {
      setErrore("We couldn't open this picture. Try a JPG or PNG.")
    }
  }

  async function salva(ricorso: boolean) {
    setInvio(true)
    setErrore('')
    try {
      const modifiche: Parameters<typeof cambiaUtente>[0] = { avatar }
      if (banner !== bannerSalvato) {
        modifiche.banner = banner // un'immagine pesa: si manda solo quando cambia
        modifiche.ricorso = ricorso
      }
      cambia(await cambiaUtente(modifiche))
      setBannerSalvato(banner)
      setFermata('')
      props.salvato()
    } catch (guasto) {
      gestisci(guasto)
    }
    setInvio(false)
  }

  function gestisci(guasto: unknown) {
    if (guasto instanceof ErroreServer && guasto.codice === 'foto_fermata') {
      setFermata(guasto.messaggio)
      return
    }
    setFermata('')
    setErrore(messaggioDi(guasto))
    if (guasto instanceof ErroreServer && guasto.codice === 'foto_rifiutata') {
      // si torna al poster di prima: così il resto dell'aspetto si può salvare
      props.provaBanner(bannerSalvato)
      if (bannerSalvato === 'caricato' || bannerSalvato.startsWith('data:')) {
        setMiaImmagine(bannerSalvato)
      } else {
        setMiaImmagine('')
      }
    }
  }

  function mandaModulo(evento: SubmitEvent) {
    evento.preventDefault()
    salva(false)
  }

  let scritta = 'Save look'
  if (invio) {
    scritta = 'Saving…'
    if (banner !== bannerSalvato && banner.startsWith('data:')) {
      scritta = 'Checking your photo…'
    }
  }

  // le parti si aprono una alla volta: così il personaggio resta in vista mentre si sceglie
  return (
    <form onSubmit={mandaModulo}>
      <details name="aspetto" open>
        <summary>Face</summary>
        <Tinte
          titolo="Skin"
          nome="pelle"
          tinte={TINTE_PELLE}
          scelta={avatar.pelle ?? 'rosata'}
          cambia={(pelle) => metti({ pelle })}
        />
        <Scelta
          titolo="Face shape"
          nome="forma_viso"
          voci={vociDi(FORME_VISO)}
          scelto={avatar.forma_viso ?? 'tondo'}
          cambia={(forma_viso) => metti({ forma_viso })}
        />
        <Scelta
          titolo="Eyes"
          nome="occhi"
          voci={vociDi(OCCHI)}
          scelto={avatar.occhi ?? 'tondi'}
          cambia={(occhi) => metti({ occhi })}
        />
        <Tinte
          titolo="Eye color"
          nome="colore_occhi"
          tinte={TINTE_OCCHI}
          scelta={avatar.colore_occhi ?? 'scuri'}
          cambia={(colore_occhi) => metti({ colore_occhi })}
        />
        <Scelta
          titolo="Nose"
          nome="naso"
          voci={vociDi(NASI)}
          scelto={avatar.naso ?? 'bottone'}
          cambia={(naso) => metti({ naso })}
        />
        <Scelta
          titolo="Freckles"
          nome="lentiggini"
          voci={vociDi(LENTIGGINI)}
          scelto={avatar.lentiggini ?? 'no'}
          cambia={(lentiggini) => metti({ lentiggini })}
        />
      </details>
      <details name="aspetto">
        <summary>Hair</summary>
        <Scelta
          titolo="Style"
          nome="capelli"
          voci={vociDi(CAPELLI)}
          scelto={avatar.capelli ?? 'corti'}
          cambia={(capelli) => {
            if (capelli === 'velo') {
              metti({ capelli, colore_capelli: '#C98BA0' }) // il velo è di stoffa: prende i colori dei vestiti
            } else if (avatar.capelli === 'velo') {
              metti({ capelli, colore_capelli: 'castano' })
            } else {
              metti({ capelli })
            }
          }}
        />
        <Tinte
          titolo={avatar.capelli === 'velo' ? 'Hijab color' : 'Hair color'}
          nome="colore_capelli"
          tinte={avatar.capelli === 'velo' ? TINTE_VESTITI : TINTE_CAPELLI}
          scelta={avatar.colore_capelli ?? 'castano'}
          cambia={(colore_capelli) => metti({ colore_capelli })}
        />
      </details>
      <details name="aspetto">
        <summary>Body</summary>
        <Scelta
          titolo="Height"
          nome="statura"
          voci={VOCI_STATURA}
          scelto={avatar.statura ?? 'media'}
          cambia={(statura) => metti({ statura })}
        />
        <Scelta
          titolo="Build"
          nome="corporatura"
          voci={vociDi(CORPORATURE)}
          scelto={avatar.corporatura ?? 'snella'}
          cambia={(corporatura) => metti({ corporatura })}
        />
      </details>
      <details name="aspetto">
        <summary>Clothes and shoes</summary>
        <Scelta
          titolo="Outfit"
          nome="vestito"
          voci={vociDi(VESTITI)}
          scelto={vestito}
          cambia={(nuovo) => props.prova(cambiaVestito(avatar, nuovo))}
        />
        <Tinte
          titolo="Top color"
          nome="maglia"
          tinte={TINTE_VESTITI}
          scelta={coloreFelpa(avatar)}
          cambia={(maglia) => metti({ maglia, corpo: coperto ? avatar.corpo : undefined })}
        />
        {/* il camice ha le maniche sue */}
        {avatar.corpo !== 'camice' && SECONDO_COLORE[vestito] !== undefined && (
          <Tinte
            titolo={SECONDO_COLORE[vestito]}
            nome="maniche"
            tinte={TINTE_VESTITI}
            scelta={avatar.maniche ?? (vestito === 'felpa' ? coloreFelpa(avatar) : CREMA)}
            cambia={(maniche) => metti({ maniche })}
          />
        )}
        <Tinte
          titolo={COLORE_SOTTO[vestito] ?? 'Pants color'}
          nome="pantaloni"
          tinte={TINTE_VESTITI}
          scelta={avatar.pantaloni ?? '#3F5573'}
          cambia={(pantaloni) => metti({ pantaloni })}
        />
        <Scelta
          titolo="Shoes"
          nome="scarpe"
          voci={vociDi(SCARPE)}
          scelto={avatar.scarpe ?? 'tela'}
          cambia={(scarpe) => metti({ scarpe })}
        />
        <Tinte
          titolo="Shoe color"
          nome="colore_scarpe"
          tinte={TINTE_VESTITI}
          scelta={avatar.colore_scarpe ?? '#BC6350'}
          cambia={(colore_scarpe) => metti({ colore_scarpe })}
        />
      </details>
      <details name="aspetto">
        <summary>Extras and poster</summary>
        {PARTI_DEL_CORPO.map((parte) => (
          <Scelta
            key={parte.posto}
            titolo={parte.titolo}
            nome={parte.posto}
            voci={vociPer(parte.posto)}
            scelto={addosso.find((oggetto) => oggetto.posto === parte.posto)?.id ?? NIENTE}
            cambia={(id) => props.prova(indossa(avatar, parte.posto, id === NIENTE ? undefined : id))}
          />
        ))}
        <Scelta
          titolo="Poster behind you"
          nome="banner"
          voci={poster}
          scelto={banner === '' ? NIENTE : banner}
          cambia={(nuovo) => cambiaPoster(nuovo === NIENTE ? '' : nuovo)}
        />
        <Link className="link" to="/shop">
          Find more in the shop
        </Link>
        <label className="bottone chiaro piccolo carica">
          Use your own picture
          <input type="file" accept="image/jpeg,image/png,image/webp" onChange={caricaPoster} />
        </label>
      </details>
      {errore !== '' && (
        <p className="errore" role="alert">
          {errore}
        </p>
      )}
      {fermata !== '' && <FotoFermata messaggio={fermata} ricorri={() => salva(true)} invio={invio} />}
      <button className="bottone salva" disabled={invio}>
        {scritta}
      </button>
    </form>
  )
}

// ---------- Dati ----------

const MINUTI_AL_GIORNO = [15, 30, 45, 60, 90, 120, 180]

function Dati() {
  const { utente, cambia } = useUtente()
  const [soprannome, setSoprannome] = useState(utente.soprannome)
  const [scuola, setScuola] = useState(utente.livello + ' ' + utente.anno)
  const [minuti, setMinuti] = useState(utente.obiettivo_minuti)
  const [settimana, setSettimana] = useState<Settimana | null>(null)
  const [giorni, setGiorni] = useState('')
  const [toccato, setToccato] = useState(false) // ha cambiato qualcosa e non l'ha salvata
  const [salvato, setSalvato] = useState(false)
  const [errore, setErrore] = useState('')
  useTrattieni(toccato ? NON_SALVATO : null)

  useEffect(() => {
    leggiProgressi()
      .then((progressi) => {
        setSettimana(progressi.settimana)
        setGiorni(String(progressi.settimana.obiettivo_prossimo))
      })
      .catch((guasto) => setErrore(messaggioDi(guasto)))
  }, [])

  async function salva(evento: SubmitEvent) {
    evento.preventDefault()
    setErrore('')
    setSalvato(false)
    const [livello, anno] = scuola.split(' ')
    try {
      cambia(
        await cambiaUtente({
          soprannome: soprannome.trim(),
          livello: livello as Livello,
          anno: anno as Anno,
          obiettivo_minuti: minuti,
        }),
      )
      if (settimana !== null && Number(giorni) !== settimana.obiettivo_prossimo) {
        const nuovo = await cambiaObiettivoStreak(Number(giorni))
        setSettimana(nuovo.settimana)
      }
      setToccato(false)
      setSalvato(true)
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }

  const tempi = [...MINUTI_AL_GIORNO]
  if (!tempi.includes(utente.obiettivo_minuti)) {
    tempi.push(utente.obiettivo_minuti)
  }

  return (
    <form onSubmit={salva} onChange={() => setToccato(true)}>
      <label className="campo">
        <span>Nickname</span>
        <input
          required
          minLength={2}
          maxLength={24}
          autoComplete="nickname"
          value={soprannome}
          onChange={(evento) => setSoprannome(evento.target.value)}
        />
      </label>
      <SceltaAnno scuola={scuola} cambia={setScuola} />
      {settimana !== null && (
        <div className="campo">
          <Scelta
            titolo="Days a week you want to study"
            nome="giorni"
            voci={VOCI_GIORNI}
            scelto={giorni}
            cambia={setGiorni}
          />
          {settimana.obiettivo_prossimo !== settimana.obiettivo && (
            <small>
              From Monday: {giorniScritti(settimana.obiettivo_prossimo)}. This week it's still{' '}
              {settimana.obiettivo}.
            </small>
          )}
        </div>
      )}
      <label className="campo">
        <span>Study time a day</span>
        <select value={minuti} onChange={(evento) => setMinuti(Number(evento.target.value))}>
          {tempi.map((tempo) => (
            <option key={tempo} value={tempo}>
              {tempo} minutes
            </option>
          ))}
        </select>
      </label>
      {errore !== '' && (
        <p className="errore" role="alert">
          {errore}
        </p>
      )}
      <button className="bottone">Save changes</button>
      <p role="status">{salvato && 'Saved.'}</p>
      <div className="campo">
        <span>Your friend code</span>
        <Codice codice={utente.codice_amico} invito={invitoAmico(utente.codice_amico)} />
      </div>
    </form>
  )
}

// ---------- Impostazioni ----------

const TEMI = [
  { valore: 'chiaro', testo: 'Day' },
  { valore: 'scuro', testo: 'Night' },
  { valore: 'dispositivo', testo: 'Same as my device' },
]

const FILTRI = [
  { valore: 'no', testo: 'Off' },
  { valore: 'protan', testo: 'Weak red (protan)' },
  { valore: 'deutan', testo: 'Weak green (deutan)' },
  { valore: 'tritan', testo: 'Weak blue (tritan)' },
]

function Impostazioni() {
  const { utente, cambia, fuori } = useUtente()
  const { preferenze, preferisci } = usePreferenze()
  const [codiceGiudici, setCodiceGiudici] = useState('')
  const [elimina, setElimina] = useState(false)
  const [risposta, setRisposta] = useState('')
  const [errore, setErrore] = useState('')

  async function prova(azione: () => Promise<void>) {
    setErrore('')
    setRisposta('')
    try {
      await azione()
    } catch (guasto) {
      setErrore(messaggioDi(guasto))
    }
  }

  return (
    <div className="impostazioni">
      <h2>Reading</h2>
      <p>For answers, outlines, quizzes and anything else you study here. Try your choices on this text.</p>
      <AreaLettura titolo="Sample text" senzaOpzioni>
        <p>
          Photosynthesis turns light, water and carbon dioxide into sugar and oxygen. It happens in the
          chloroplasts, mostly in the leaves.
        </p>
        <p>
          The light reactions come first and store energy in ATP and NADPH. The Calvin cycle then spends that
          energy to build sugar.
        </p>
      </AreaLettura>
      <PannelloLettura />

      <h2>Motion and color</h2>
      <Scelta
        titolo="Theme"
        nome="tema"
        voci={TEMI}
        scelto={preferenze.tema}
        cambia={(tema) => preferisci({ tema: tema as Preferenze['tema'] })}
      />
      <label className="spunta">
        <input
          type="checkbox"
          checked={preferenze.calma}
          onChange={(evento) => preferisci({ calma: evento.target.checked })}
        />
        <span>
          Less motion
          <small>
            Characters stay still and nothing slides or bounces. If your device already asks for this, it's on
            anyway.
          </small>
        </span>
      </label>
      <div className="campo">
        <Scelta
          titolo="Color filter"
          nome="filtro"
          voci={FILTRI}
          scelto={preferenze.filtro}
          cambia={(filtro) => preferisci({ filtro: filtro as Preferenze['filtro'] })}
        />
        <small>
          Moves apart colors that look alike to you. You never need it to use the site: colors always come
          with words or shapes. It pauses while someone shows a video.
        </small>
      </div>

      <h2>Help</h2>
      <div className="fila">
        {/* il tour è aperto finché non risulta visto (App.tsx) */}
        <button
          className="bottone chiaro"
          onClick={() => cambia({ ...utente, preferenze: { ...utente.preferenze, tour: false } })}
        >
          Take the tour
        </button>
        <Link className="bottone chiaro" to="/demo">
          See the demo
        </Link>
      </div>

      <h2>Account</h2>

      <form
        className="campo"
        onSubmit={(evento) => {
          evento.preventDefault()
          prova(async () => {
            cambia(await cambiaUtente({ codice_giudici: codiceGiudici.trim() }))
            setCodiceGiudici('')
            setRisposta('Code sent. If it is right, your AI limits are gone.')
          })
        }}
      >
        <label htmlFor="codice-giudici">Judge code</label>
        <div className="riga-codice">
          <input
            id="codice-giudici"
            required
            maxLength={100}
            autoComplete="off"
            value={codiceGiudici}
            onChange={(evento) => setCodiceGiudici(evento.target.value)}
          />
          <button className="bottone">Use code</button>
        </div>
      </form>

      {errore !== '' && (
        <p className="errore" role="alert">
          {errore}
        </p>
      )}
      <p role="status">{risposta}</p>

      <p className="aiuto">
        You're logged in as {utente.email}. <Link to="/privacy">What we save and who sees it</Link>
      </p>
      <div className="fila">
        <button
          className="bottone chiaro"
          onClick={() =>
            prova(async () => {
              await esci()
              fuori()
            })
          }
        >
          Log out
        </button>
        {!elimina && (
          <button className="link" onClick={() => setElimina(true)}>
            Delete account
          </button>
        )}
      </div>
      {elimina && (
        <div className="campo">
          <p>
            This deletes your account, your PDFs in this browser, your coins and streaks right away. You can't
            undo it.
          </p>
          <div className="fila">
            <button
              className="bottone rosso"
              onClick={() =>
                prova(async () => {
                  await eliminaAccount()
                  // il lettore di PDF pesa: si scarica solo adesso che serve
                  const { eliminaTutto } = await import('./archivio.ts')
                  await eliminaTutto(utente.id)
                  fuori()
                })
              }
            >
              Delete everything
            </button>
            <button className="bottone chiaro" onClick={() => setElimina(false)}>
              Cancel
            </button>
          </div>
        </div>
      )}
      {/* qui c'è sempre: la faccina dell'AI, che la mostra pure, con l'AI spenta non compare */}
      <InCrisi />
    </div>
  )
}

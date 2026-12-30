// Come ci si fa la faccia nel profilo: forme da scegliere su piccole figure, e cursori che le spostano e le ingrandiscono.
// Le figure sono foto dei tratti veri: le rifà figure_tratti.mjs, tra le prove.
import type { Avatar } from './api.ts'
import {
  altezzaDi,
  BARBE,
  BOCCHE,
  COLORI_OCCHI,
  FORME_VISO,
  larghezzaDi,
  NASI,
  NEI,
  OCCHI,
  PELLI,
  SOPRACCIGLIA,
  tinteDi,
} from './aspetto.ts'
import { Scelta } from './Pezzi.tsx'
import { Tinte } from './Tinte.tsx'
import './Tratti.css'

/** Una scelta fatta di figure: sotto ognuna c'è il nome. `figure` è l'inizio del nome dei file in public/tratti. */
export function Figure(props: {
  titolo: string
  nome: string
  figure: string
  voci: Record<string, string>
  scelto: string
  cambia: (valore: string) => void
}) {
  return (
    <fieldset className="scelta figure">
      <legend>{props.titolo}</legend>
      <div>
        {Object.entries(props.voci).map(([valore, testo]) => (
          <label key={valore}>
            <input
              type="radio"
              name={props.nome}
              value={valore}
              checked={props.scelto === valore}
              onChange={() => props.cambia(valore)}
            />
            <img
              src={`/tratti/${props.figure}_${valore}.webp`}
              alt=""
              width={96}
              height={72}
              loading="lazy"
            />
            {testo}
          </label>
        ))}
      </div>
    </fieldset>
  )
}

/** I nomi dei cursori dentro l'avatar. */
type Misura = {
  [voce in keyof Avatar]-?: NonNullable<Avatar[voce]> extends number ? voce : never
}[keyof Avatar]

interface VoceCursore {
  misura: Misura
  nome: string
  meno: string // cosa succede andando a sinistra, e a destra
  piu: string
}

const GRANDEZZA = { nome: 'Size', meno: 'Small', piu: 'Big' }
const ALTEZZA = { nome: 'Position', meno: 'Low', piu: 'High' }
const DISTANZA = { nome: 'Spacing', meno: 'Close', piu: 'Apart' }
const GIRO = { nome: 'Tilt', meno: 'Down', piu: 'Up' }

const CURSORI: Record<string, VoceCursore[]> = {
  Eyes: [
    { misura: 'occhi_grandezza', ...GRANDEZZA },
    { misura: 'occhi_altezza', ...ALTEZZA },
    { misura: 'occhi_distanza', ...DISTANZA },
    { misura: 'occhi_giro', ...GIRO },
  ],
  Eyebrows: [
    { misura: 'sopracciglia_grandezza', ...GRANDEZZA },
    { misura: 'sopracciglia_altezza', ...ALTEZZA },
    { misura: 'sopracciglia_distanza', ...DISTANZA },
    { misura: 'sopracciglia_giro', ...GIRO },
  ],
  Nose: [
    { misura: 'naso_grandezza', ...GRANDEZZA },
    { misura: 'naso_altezza', ...ALTEZZA },
  ],
  Mouth: [
    { misura: 'bocca_grandezza', ...GRANDEZZA },
    { misura: 'bocca_altezza', ...ALTEZZA },
  ],
}

function Cursore(props: {
  di: string // di che cosa, per chi non vede la pagina: "Eyes size"
  voce: VoceCursore
  valore: number
  cambia: (valore: number) => void
}) {
  const { nome, meno, piu } = props.voce
  return (
    <label className="regola">
      <span>
        <span className="nascosto">{props.di} </span>
        {nome}
      </span>
      <span aria-hidden="true">{meno}</span>
      <input
        type="range"
        min={-100}
        max={100}
        step={5}
        value={props.valore}
        onChange={(evento) => props.cambia(Number(evento.target.value))}
      />
      <span aria-hidden="true">{piu}</span>
    </label>
  )
}

interface ProprietaTratti {
  avatar: Avatar
  metti: (modifiche: Avatar) => void
}

/** I cursori di un tratto, con il tasto per rimetterli in mezzo quando se n'è mosso uno. */
function Cursori({ di, avatar, metti }: ProprietaTratti & { di: string }) {
  const dritti: Avatar = {}
  let mossi = false
  for (const { misura } of CURSORI[di]) {
    dritti[misura] = undefined
    if ((avatar[misura] ?? 0) !== 0) {
      mossi = true
    }
  }
  return (
    <div className="cursori">
      {CURSORI[di].map((voce) => (
        <Cursore
          key={voce.misura}
          di={di}
          voce={voce}
          valore={avatar[voce.misura] ?? 0}
          cambia={(valore) => metti({ [voce.misura]: valore })}
        />
      ))}
      {/* spento con `disabled` perderebbe il fuoco proprio mentre lo si preme */}
      <button type="button" className="link" aria-disabled={!mossi} onClick={() => metti(dritti)}>
        Reset {di.toLowerCase()}
      </button>
    </div>
  )
}

const TINTE_PELLE = tinteDi(PELLI)
const TINTE_OCCHI = tinteDi(COLORI_OCCHI)
const SI_O_NO = [
  { valore: 'no', testo: 'No' },
  { valore: 'si', testo: 'Yes' },
]

/** Le parti del viso: ognuna si apre da sola, e il personaggio intanto si vede da vicino. */
export function PartiDelViso({ avatar, metti }: ProprietaTratti) {
  return (
    <>
      <details name="aspetto" data-scena="viso">
        <summary>Face</summary>
        <Tinte
          titolo="Skin"
          nome="pelle"
          tinte={TINTE_PELLE}
          scelta={avatar.pelle ?? 'rosata'}
          cambia={(pelle) => metti({ pelle })}
        />
        <Figure
          titolo="Face shape"
          nome="forma_viso"
          figure="viso"
          voci={FORME_VISO}
          scelto={avatar.forma_viso ?? 'tondo'}
          cambia={(forma_viso) => metti({ forma_viso })}
        />
        <Scelta
          titolo="Rosy cheeks"
          nome="guance"
          voci={SI_O_NO}
          scelto={avatar.guance ?? 'no'}
          cambia={(guance) => metti({ guance })}
        />
        <Scelta
          titolo="Freckles"
          nome="lentiggini"
          voci={SI_O_NO}
          scelto={avatar.lentiggini ?? 'no'}
          cambia={(lentiggini) => metti({ lentiggini })}
        />
        <Figure
          titolo="Beauty mark"
          nome="nei"
          figure="neo"
          voci={NEI}
          scelto={avatar.nei ?? 'nessuno'}
          cambia={(nei) => metti({ nei })}
        />
      </details>
      <details name="aspetto" data-scena="viso">
        <summary>Eyes</summary>
        <Figure
          titolo="Eye shape"
          nome="occhi"
          figure="occhi"
          voci={OCCHI}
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
        <Cursori di="Eyes" avatar={avatar} metti={metti} />
      </details>
      <details name="aspetto" data-scena="viso">
        <summary>Eyebrows</summary>
        <Figure
          titolo="Eyebrow shape"
          nome="sopracciglia"
          figure="sopracciglia"
          voci={SOPRACCIGLIA}
          scelto={avatar.sopracciglia ?? 'morbide'}
          cambia={(sopracciglia) => metti({ sopracciglia })}
        />
        <Cursori di="Eyebrows" avatar={avatar} metti={metti} />
      </details>
      <details name="aspetto" data-scena="viso">
        <summary>Nose</summary>
        <Figure
          titolo="Nose shape"
          nome="naso"
          figure="naso"
          voci={NASI}
          scelto={avatar.naso ?? 'bottone'}
          cambia={(naso) => metti({ naso })}
        />
        <Cursori di="Nose" avatar={avatar} metti={metti} />
      </details>
      <details name="aspetto" data-scena="viso">
        <summary>Mouth</summary>
        <Figure
          titolo="Mouth shape"
          nome="bocca"
          figure="bocca"
          voci={BOCCHE}
          scelto={avatar.bocca ?? 'sorriso'}
          cambia={(bocca) => metti({ bocca })}
        />
        <Cursori di="Mouth" avatar={avatar} metti={metti} />
      </details>
    </>
  )
}

export function SceltaBarba({ avatar, metti }: ProprietaTratti) {
  return (
    <Figure
      titolo="Facial hair"
      nome="barba"
      figure="barba"
      voci={BARBE}
      scelto={avatar.barba ?? 'nessuna'}
      cambia={(barba) => metti({ barba })}
    />
  )
}

/** Altezza e larghezza: due cursori come quelli del viso. */
export function CursoriDelCorpo({ avatar, metti }: ProprietaTratti) {
  return (
    <div className="cursori">
      <Cursore
        di="Body"
        voce={{ misura: 'altezza', nome: 'Height', meno: 'Short', piu: 'Tall' }}
        valore={altezzaDi(avatar)}
        cambia={(altezza) => metti({ altezza })}
      />
      <Cursore
        di="Body"
        voce={{ misura: 'larghezza', nome: 'Width', meno: 'Slim', piu: 'Wide' }}
        valore={larghezzaDi(avatar)}
        cambia={(larghezza) => metti({ larghezza })}
      />
    </div>
  )
}

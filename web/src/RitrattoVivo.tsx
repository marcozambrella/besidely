// Una persona viva, o Sid, al posto della foto: stessa misura e stessa inquadratura di Ritratto, quindi si scambiano.
import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import type { Gesto } from './animazioni.ts'
import type { Avatar } from './api.ts'
import type { NomeAttesa } from './attese.ts'
import type { SidDi } from './foto.ts'
import { Riparo } from './Pezzi.tsx'
import { Ritratto } from './Ritratto.tsx'
import { useCalma } from './schermo.ts'
import { cambia, metti, togli, useVivi } from './vivi.ts'
import type { ChiVive } from './vivi.ts'
import './RitrattoVivo.css'

// Three.js pesa più di tutto il resto: si carica solo quando serve
const Palco = lazy(() => import('./Palco.tsx'))

/** Si anima solo se si vede. Prima di essere pronto, con "Less motion" o se non c'è posto è una foto. */
function Tela({ chi, foto, suVivo }: { chi: ChiVive; foto: ReactNode; suVivo?: () => void }) {
  const calma = useCalma()
  const posto = useRef<HTMLSpanElement>(null)
  const tela = useRef<HTMLCanvasElement>(null)
  const numero = useRef<number | null>(null)
  const [siVede, setSiVede] = useState(false)
  const [disegnata, setDisegnata] = useState(false)
  const descrizione = JSON.stringify(chi) // così si capisce se è cambiato

  useEffect(() => {
    const occhio = new IntersectionObserver((voci) => {
      setSiVede(voci[voci.length - 1].isIntersecting)
    })
    occhio.observe(posto.current!)
    return () => occhio.disconnect()
  }, [])

  useEffect(() => {
    if (!siVede || calma) {
      return
    }
    const mio = metti({ chi, tela: tela.current!, disegnato: () => setDisegnata(true) })
    numero.current = mio
    return () => {
      togli(mio)
      numero.current = null
      setDisegnata(false)
    }
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [siVede, calma])

  useEffect(() => {
    if (numero.current !== null) {
      cambia(numero.current, JSON.parse(descrizione) as ChiVive)
    }
  }, [descrizione])

  useEffect(() => {
    if (disegnata && suVivo !== undefined) {
      suVivo()
    }
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [disegnata])

  return (
    <span className="ritratto-vivo" ref={posto}>
      {!disegnata && foto}
      <canvas
        className="ritratto"
        ref={tela}
        width={450}
        height={595}
        hidden={!disegnata}
        aria-hidden="true"
      />
    </span>
  )
}

interface Proprieta {
  avatar: Avatar
  nome: string
  dorme?: boolean // per chi non c'è
  seduto?: boolean // sul bordo del ripiano, con le gambe in avanti
  attesa?: NomeAttesa // sempre quella, per esempio `scrivere` per chi sta studiando; senza, decide la regia
}

export function RitrattoVivo({ avatar, nome, dorme, seduto, attesa }: Proprieta) {
  return (
    <Tela
      chi={{ avatar, dorme, seduto, attesa }}
      foto={<Ritratto soggetto={{ avatar, seduto }} nome={nome} />}
    />
  )
}

/** `suVivo`: da adesso si muove, quindi un gesto si vede. */
export function SidVivo({ sid, gesto, suVivo }: { sid: SidDi; gesto: Gesto | null; suVivo: () => void }) {
  return <Tela chi={{ ...sid, gesto }} foto={<Ritratto soggetto={sid} nome="Sid" />} suVivo={suVivo} />
}

/** Sta una volta sola, in App.tsx, accanto a Fotografo. Esiste solo finché c'è qualcuno da animare. */
export function PalcoDeiVivi() {
  const vivi = useVivi()
  if (vivi.length === 0) {
    return null
  }
  return (
    <Riparo>
      <Suspense fallback={null}>
        <Palco vivi={vivi} />
      </Suspense>
    </Riparo>
  )
}

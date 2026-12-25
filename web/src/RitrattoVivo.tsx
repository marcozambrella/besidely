// Una persona viva al posto della foto: stessa misura e stessa inquadratura di Ritratto, quindi si scambiano.
import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import type { Avatar } from './api.ts'
import type { NomeAttesa } from './attese.ts'
import { Riparo } from './Pezzi.tsx'
import { Ritratto } from './Ritratto.tsx'
import { useCalma } from './schermo.ts'
import { metti, useVivi } from './vivi.ts'
import './RitrattoVivo.css'

// Three.js pesa più di tutto il resto: si carica solo quando serve
const Palco = lazy(() => import('./Palco.tsx'))

interface Proprieta {
  avatar: Avatar
  nome: string
  dorme?: boolean // per chi non c'è
  seduto?: boolean // sul bordo del ripiano, con le gambe in avanti
  attesa?: NomeAttesa // sempre quella, per esempio `scrivere` per chi sta studiando; senza, decide la regia
}

/** Si anima solo se si vede. Prima di essere pronta, con "Less motion" o se non c'è posto è una foto. */
export function RitrattoVivo({ avatar, nome, dorme, seduto, attesa }: Proprieta) {
  const calma = useCalma()
  const posto = useRef<HTMLSpanElement>(null)
  const tela = useRef<HTMLCanvasElement>(null)
  const [siVede, setSiVede] = useState(false)
  const [disegnata, setDisegnata] = useState(false)
  const descrizione = JSON.stringify(avatar)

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
    const togli = metti({
      avatar: descrizione,
      dorme: dorme === true,
      seduto: seduto === true,
      attesa,
      tela: tela.current!,
      disegnato: () => setDisegnata(true),
    })
    return () => {
      togli()
      setDisegnata(false)
    }
  }, [siVede, calma, descrizione, dorme, seduto, attesa])

  return (
    <span className="ritratto-vivo" ref={posto}>
      {!disegnata && <Ritratto soggetto={{ avatar, seduto }} nome={nome} />}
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

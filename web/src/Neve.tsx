// Ogni tanto nevica, dietro le finestre di lofi e salotto. Lo decide l'ora del server, così nella stanza la vedono tutti insieme.
import { useEffect, useMemo } from 'react'
import { useFrame } from '@react-three/fiber'
import { CircleGeometry, InstancedMesh, MathUtils, MeshBasicMaterial, Object3D } from 'three'
import { useExtra } from './fatica.ts'
import { liberaCopie } from './modelli.ts'
import { useCalma } from './schermo.ts'

// il centro del vetro e le sue misure, come in modelli3d/crea_luoghi.py
const FINESTRE: Record<string, { x: number; y: number; largo: number; alto: number }> = {
  lofi: { x: -2.55, y: 2.4, largo: 1.2, alto: 1.4 },
  salotto: { x: -2.25, y: 2.25, largo: 1.1, alto: 1.3 },
}
const DIETRO = -2.18 // davanti alle colline, e dietro al legno che divide i vetri
const FIOCCHI = 60
const OGNI = 50 // minuti
const DURA = 10 // minuti, compreso quello in cui comincia e quello in cui smette

/** Quanto nevica adesso, da 0 a 1. "scarto" è l'ora del server meno la nostra. */
function quantaNeve(scarto: number): number {
  const minuto = ((Date.now() + scarto) / 60_000) % OGNI
  return MathUtils.smoothstep(minuto, 0, 1) - MathUtils.smoothstep(minuto, DURA - 1, DURA)
}

const fiocco = new Object3D() // uno solo: prende il posto di ognuno, e si segna

interface ProprietaNeve {
  quale: string
  scarto: number // millisecondi
}

function Fiocchi({ quale, scarto }: ProprietaNeve) {
  const { x, y, largo, alto } = FINESTRE[quale]
  const fiocchi = useMemo(() => {
    const maglia = new InstancedMesh(new CircleGeometry(1, 7), new MeshBasicMaterial(), FIOCCHI)
    maglia.frustumCulled = false
    return maglia
  }, [])
  useEffect(() => () => liberaCopie(fiocchi), [fiocchi])

  useFrame((stato) => {
    const tempo = stato.clock.elapsedTime
    const cadono = Math.round(quantaNeve(scarto) * FIOCCHI)
    fiocchi.visible = cadono > 0
    if (cadono === 0) {
      return
    }
    fiocchi.count = cadono
    for (let numero = 0; numero < cadono; numero++) {
      // sparsi, ma sempre gli stessi: sono i numeri della sezione aurea
      const vicino = (numero * 0.7549) % 1 // i più vicini sono più grandi e cadono più in fretta
      const sceso = (tempo * (0.1 + 0.1 * vicino) + numero * 0.37) % alto
      const diLato = ((numero * 0.618) % 1) * 0.94 - 0.47
      const ondeggia = 0.03 * Math.sin(tempo * 0.8 + numero)
      fiocco.position.set(x + diLato * largo + ondeggia, y + alto / 2 - sceso, DIETRO)
      fiocco.scale.setScalar(0.007 + 0.009 * vicino)
      fiocco.updateMatrix()
      fiocchi.setMatrixAt(numero, fiocco.matrix)
    }
    fiocchi.instanceMatrix.needsUpdate = true
  })

  return <primitive object={fiocchi} />
}

/** Con "Less motion" non nevica: fiocchi fermi a mezz'aria sarebbero strani. */
export function Neve({ quale, scarto }: ProprietaNeve) {
  const fermo = useCalma()
  const extra = useExtra()
  if (!(quale in FINESTRE) || fermo || !extra) {
    return null
  }
  return <Fiocchi quale={quale} scarto={scarto} />
}

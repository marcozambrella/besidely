// I piccioni della piazza: fanno due passi, si fermano, beccano per terra. Ogni parte del corpo è una pallina schiacciata,
// e con una maglia sola si disegnano tutte insieme.
import { useEffect, useMemo } from 'react'
import { useFrame } from '@react-three/fiber'
import { Color, InstancedMesh, MathUtils, MeshLambertMaterial, Object3D, SphereGeometry } from 'three'
import { useExtra } from './fatica.ts'
import { useCalma } from './schermo.ts'

// attorno a dove passeggia ognuno: x e z, in metri. Mai dove camminano le persone della stanza
const PIAZZE: Record<string, [number, number][]> = {
  spagna: [
    [-1.6, 3.9],
    [1.5, 4.2],
    [0.2, 5.2],
    [5.5, 2.3],
    [6.4, 1.3],
    [-5.7, 2],
    [-6.6, 0.9],
    [5.9, -2],
    [-6, -2.8],
    [-0.4, -4.4],
    [7.2, 3],
    [-7.4, 3],
  ],
  parigi: [
    [-0.6, 4.4],
    [0.9, 4.9],
    [6.2, 1.2],
    [6.9, 0.2],
    [-6.3, 0.8],
  ],
}

type Parte = { dove: [number, number, number]; misure: [number, number, number]; tinta: string }

const PARTI: Parte[] = [
  { dove: [0, 0.13, 0], misure: [0.07, 0.065, 0.12], tinta: '#8E9DB3' }, // il corpo
  { dove: [0, 0.2, 0.1], misure: [0.04, 0.06, 0.045], tinta: '#5F8F8A' }, // il collo, verde
  { dove: [0, 0.255, 0.12], misure: [0.036, 0.036, 0.04], tinta: '#6F7F98' }, // la testa
  { dove: [0, 0.25, 0.168], misure: [0.012, 0.01, 0.028], tinta: '#3E4452' }, // il becco
  { dove: [0, 0.125, -0.14], misure: [0.04, 0.018, 0.09], tinta: '#67748C' }, // la coda
  { dove: [-0.03, 0.035, 0], misure: [0.009, 0.045, 0.012], tinta: '#D9715A' }, // le zampe
  { dove: [0.03, 0.035, 0], misure: [0.009, 0.045, 0.012], tinta: '#D9715A' },
]
const GRANDE = 1.25
const GIRO = 9 // secondi: prima cammina, poi becca
const RAGGIO = 0.45

function creaPiccioni(quanti: number): InstancedMesh {
  const materiale = new MeshLambertMaterial()
  const maglia = new InstancedMesh(new SphereGeometry(1, 9, 6), materiale, quanti * PARTI.length)
  maglia.frustumCulled = false
  const tinta = new Color()
  for (let numero = 0; numero < quanti * PARTI.length; numero++) {
    maglia.setColorAt(numero, tinta.set(PARTI[numero % PARTI.length].tinta))
  }
  return maglia
}

function libera(maglia: InstancedMesh) {
  maglia.geometry.dispose()
  const materiale = maglia.material as MeshLambertMaterial
  materiale.dispose()
  maglia.dispose()
}

const corpo = new Object3D() // uno solo per tutti: prende il posto di uno, si segnano le parti, e passa al prossimo
const parte = new Object3D()
corpo.rotation.order = 'YXZ'
corpo.scale.setScalar(GRANDE)
corpo.add(parte)

function mettiInPosa([x, z]: [number, number], numero: number, tempo: number) {
  const ora = tempo / GIRO + numero * 0.37
  const quota = ora % 1
  const passi = MathUtils.smoothstep(quota, 0, 0.45)
  const giro = (Math.floor(ora) + passi) * 1.3 + numero * 2
  // becca tre volte, quando è fermo
  let chino = 0
  if (quota > 0.5 && quota < 0.95) {
    chino = 0.75 * Math.max(0, Math.sin((quota - 0.5) * 42))
  }
  corpo.position.set(x + RAGGIO * Math.cos(giro), 0, z - RAGGIO * Math.sin(giro))
  corpo.rotation.set(chino, giro + Math.PI, 0)
}

function InPiazza({ posti }: { posti: [number, number][] }) {
  const fermo = useCalma()
  const maglia = useMemo(() => creaPiccioni(posti.length), [posti])
  useEffect(() => () => libera(maglia), [maglia])

  useFrame((stato) => {
    const tempo = fermo ? 6 : stato.clock.elapsedTime
    for (let numero = 0; numero < posti.length; numero++) {
      mettiInPosa(posti[numero], numero, tempo)
      for (let quale = 0; quale < PARTI.length; quale++) {
        parte.position.set(...PARTI[quale].dove)
        parte.scale.set(...PARTI[quale].misure)
        corpo.updateMatrixWorld()
        maglia.setMatrixAt(numero * PARTI.length + quale, parte.matrixWorld)
      }
    }
    maglia.instanceMatrix.needsUpdate = true
  })

  return <primitive object={maglia} />
}

export function Piccioni({ quale }: { quale: string }) {
  const posti = PIAZZE[quale]
  const extra = useExtra()
  if (posti === undefined || !extra) {
    return null
  }
  return <InPiazza posti={posti} />
}

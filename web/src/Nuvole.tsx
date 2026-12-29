// Le nuvole: palle bianche vicine, che attraversano piano il cielo. La luce è quella del luogo, quindi cambiano con l'ora.
import { useEffect, useMemo } from 'react'
import { useFrame } from '@react-three/fiber'
import { InstancedMesh, MeshLambertMaterial, Object3D, SphereGeometry } from 'three'
import { useCalma } from './schermo.ts'

type Cielo = {
  larghezza: number // da -larghezza a larghezza, poi ricominciano da capo
  nuvole: [number, number, number, number][] // x, altezza, z, quanto è grande
}

// le più alte si vedono solo dal telefono, che ha tanto cielo
const CIELI: Record<string, Cielo> = {
  colosseo: {
    larghezza: 46,
    nuvole: [
      [-27, 12.6, -60, 2.1],
      [4, 13.2, -58, 1.9],
      [24, 12.4, -58, 1.8],
      [-10, 17.5, -60, 2],
      [-19, 22, -58, 2.2],
      [8, 24, -60, 2.3],
      [30, 21, -58, 2],
    ],
  },
  parigi: {
    larghezza: 46,
    nuvole: [
      [-30, 12.6, -58, 2],
      [-9, 14.6, -58, 2.2],
      [13, 12.4, -58, 1.9],
      [34, 14, -58, 2.3],
      [-20, 21, -58, 2.2],
      [4, 24, -58, 2.4],
      [26, 22, -58, 2],
    ],
  },
  spagna: {
    larghezza: 46,
    nuvole: [
      [-28, 13.6, -58, 2],
      [-7, 14.6, -58, 2.1],
      [15, 13.2, -58, 1.9],
      [36, 14.8, -58, 2.2],
      [-16, 21, -58, 2.2],
      [5, 24, -58, 2.4],
      [27, 21.5, -58, 2],
    ],
  },
  washington: {
    larghezza: 46,
    nuvole: [
      [-32, 10.4, -62, 1.7],
      [-12, 11.6, -62, 1.8],
      [8, 10, -62, 1.6],
      [29, 11.4, -62, 1.9],
      [-22, 19, -62, 2],
      [2, 22, -62, 2.2],
      [23, 20, -62, 1.9],
    ],
  },
  casa: {
    larghezza: 70,
    nuvole: [
      [-34, 31, -50, 2.6],
      [20, 34, -54, 3],
      [52, 30, -50, 2.4],
      [-8, 41, -52, 2.8],
      [-60, 38, -54, 3.2],
      [6, 50, -50, 2.6],
      [38, 47, -52, 2.8],
    ],
  },
}
const VELOCITA = 0.22 // metri al secondo

// una nuvola: quattro palle, dove stanno e quanto sono grandi
const PALLE = [
  [0, 0, 1],
  [-1.15, -0.2, 0.72],
  [1.1, -0.15, 0.8],
  [0.45, 0.35, 0.75],
]

function creaNuvole(quante: number): InstancedMesh {
  const materiale = new MeshLambertMaterial({
    color: '#FFFFFF',
    emissive: '#FFFFFF',
    emissiveIntensity: 0.12,
  })
  const nuvole = new InstancedMesh(new SphereGeometry(1, 14, 9), materiale, quante * PALLE.length)
  nuvole.frustumCulled = false
  return nuvole
}

function libera(nuvole: InstancedMesh) {
  nuvole.geometry.dispose()
  const materiale = nuvole.material as MeshLambertMaterial
  materiale.dispose()
  nuvole.dispose()
}

const palla = new Object3D() // una sola: prende il posto di ognuna, e si segna

function InCielo({ cielo }: { cielo: Cielo }) {
  const fermo = useCalma()
  const maglia = useMemo(() => creaNuvole(cielo.nuvole.length), [cielo])
  useEffect(() => () => libera(maglia), [maglia])

  useFrame((stato) => {
    const strada = fermo ? 0 : stato.clock.elapsedTime * VELOCITA
    let numero = 0
    for (const [x, y, z, grande] of cielo.nuvole) {
      const lungo = 2 * cielo.larghezza
      const qui = ((x + strada + cielo.larghezza) % lungo) - cielo.larghezza
      for (const [lato, su, misura] of PALLE) {
        palla.position.set(qui + lato * grande, y + su * grande, z)
        palla.scale.set(misura * grande, misura * grande * 0.62, misura * grande * 0.6)
        palla.updateMatrix()
        maglia.setMatrixAt(numero, palla.matrix)
        numero++
      }
    }
    maglia.instanceMatrix.needsUpdate = true
  })
  return <primitive object={maglia} />
}

export function Nuvole({ quale }: { quale: string }) {
  const cielo = CIELI[quale]
  if (cielo === undefined) {
    return null
  }
  return <InCielo cielo={cielo} />
}

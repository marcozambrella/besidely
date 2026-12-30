// Dietro ai vetri del palazzo si intravedono le stanze in cui poi si entra: lofi, salotto e gaming, tre finestre l'una.
// Sono foto delle stanze vere, in fondo ai vani delle finestre: scorci.webp ha una colonna per finestra, dal basso e da
// sinistra, con sopra com'è di giorno e sotto com'è di sera.
import { useEffect, useMemo, useRef } from 'react'
import { useTexture } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { Color, MathUtils, PlaneGeometry, SRGBColorSpace } from 'three'
import type { BufferGeometry, MeshBasicMaterial, Object3D } from 'three'
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js'
import { lampadeAdesso } from './ore.ts'

const FILE = 3
const COLONNE = 6
const LARGA = 1.24 // metri, il vetro
const ALTA = 2
const IN_FONDO = 0.85 // metri dietro al vetro: il vano è profondo 0,9

// di giorno, dalla strada, dentro è un po' più buio che fuori; la sera le stanze si accendono
const DI_GIORNO = new Color().setScalar(0.88)
const DI_SERA = new Color().setScalar(1.25)

/** Uno scorcio per finestra, tutti in un pezzo solo. `riga` è 1 per quelli di giorno e 0 per quelli di sera. */
function creaScorci(scena: Object3D, riga: number): BufferGeometry {
  const piani = []
  for (let fila = 0; fila < FILE; fila++) {
    for (let colonna = 0; colonna < COLONNE; colonna++) {
      const numero = fila * COLONNE + colonna
      const piano = new PlaneGeometry(LARGA, ALTA)
      const uv = piano.getAttribute('uv')
      for (let i = 0; i < uv.count; i++) {
        uv.setXY(i, (numero + uv.getX(i)) / (FILE * COLONNE), (riga + uv.getY(i)) / 2)
      }
      const { x, y, z } = scena.getObjectByName(`vetro_${fila}_${colonna}`)!.position
      piano.translate(x, y, z - IN_FONDO)
      piani.push(piano)
    }
  }
  return mergeGeometries(piani)
}

export function Scorci({ scena }: { scena: Object3D }) {
  const immagine = useTexture('/palazzo/scorci.webp')
  immagine.colorSpace = SRGBColorSpace
  const giorno = useMemo(() => creaScorci(scena, 1), [scena])
  const sera = useMemo(() => creaScorci(scena, 0), [scena])
  useEffect(() => {
    return () => {
      giorno.dispose()
      sera.dispose()
    }
  }, [giorno, sera])

  const accese = useRef<MeshBasicMaterial>(null)
  useFrame(() => {
    accese.current!.opacity = MathUtils.smoothstep(lampadeAdesso(), 0.2, 0.7)
  })

  return (
    <>
      <mesh geometry={giorno}>
        <meshBasicMaterial map={immagine} color={DI_GIORNO} toneMapped={false} />
      </mesh>
      <mesh geometry={sera} position-z={0.01}>
        <meshBasicMaterial ref={accese} map={immagine} color={DI_SERA} toneMapped={false} transparent />
      </mesh>
    </>
  )
}

// Un cane che attraversa i prati di Parigi e un gatto seduto in Piazza di Spagna. Tutti e due si fermano a destra della
// lavagna: dietro alle panche li coprirebbe chi si siede per primo.
// I pezzi arrivano smontati (modelli3d/crea_animali.py), come per la folla: qui si rimontano e si muovono.
import { Suspense, useEffect, useMemo, useRef } from 'react'
import type { ReactNode } from 'react'
import { useGLTF } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { CircleGeometry, MathUtils, MeshBasicMaterial, MeshLambertMaterial } from 'three'
import type { BufferGeometry, Group, Mesh } from 'three'
import { useExtra } from './fatica.ts'
import { indirizzoModello } from './modelli.ts'
import { Riparo } from './Pezzi.tsx'
import { useCalma } from './schermo.ts'

const PASSO = 1.1 // metri al secondo
const LATO = 10 // metri: spunta da una parte e sparisce dall'altra, fuori dalla vista
const PRATO = 6 // metri a destra del centro: lì si ferma ad annusare
const PENDE = -0.05 // va un po' di sbieco: è l'unica strada senza fiori in mezzo
const ANNUSA = 6 // secondi
const LONTANO = 25 // secondi fuori dalla vista, prima di tornare
const ZAMPE = [
  { x: -0.07, z: 0.17, fase: 0 },
  { x: 0.07, z: 0.17, fase: Math.PI },
  { x: -0.07, z: -0.15, fase: Math.PI },
  { x: 0.07, z: -0.15, fase: 0 },
]

function useMateriali() {
  const materiali = useMemo(() => {
    return {
      pelo: new MeshLambertMaterial({ vertexColors: true }),
      ombra: new MeshBasicMaterial({ color: '#4A2E22', transparent: true, opacity: 0.35, depthWrite: false }),
      tondo: new CircleGeometry(0.2, 16),
    }
  }, [])
  useEffect(() => {
    return () => {
      materiali.pelo.dispose()
      materiali.ombra.dispose()
      materiali.tondo.dispose()
    }
  }, [materiali])
  return materiali
}

function usePezzi() {
  const modello = useGLTF(indirizzoModello('animali'), false)
  return (nome: string): BufferGeometry => (modello.scene.getObjectByName(nome) as Mesh).geometry
}

/** Dove si trova il cane: "lungo" va da -LATO a LATO, "verso" è 1 all'andata e -1 al ritorno. */
function doveCane(tempo: number) {
  const giro = (2 * LATO) / PASSO + ANNUSA + LONTANO
  const verso = Math.floor(tempo / giro) % 2 === 0 ? 1 : -1
  const passati = tempo % giro
  const primaDiAnnusare = LATO + PRATO * verso // metri
  const quandoArriva = primaDiAnnusare / PASSO
  const annusa = passati > quandoArriva && passati < quandoArriva + ANNUSA
  let metri = passati * PASSO
  if (passati > quandoArriva) {
    metri = Math.max(primaDiAnnusare, (passati - ANNUSA) * PASSO)
  }
  return { lungo: (metri - LATO) * verso, verso, annusa }
}

function Cane({ z }: { z: number }) {
  const pezzo = usePezzi()
  const { pelo, ombra, tondo } = useMateriali()
  const fermo = useCalma()
  const cane = useRef<Group>(null)
  const testa = useRef<Mesh>(null)
  const coda = useRef<Mesh>(null)
  const zampe = useRef<(Mesh | null)[]>([])

  useFrame((stato, passato) => {
    const tempo = fermo ? (LATO + PRATO) / PASSO + 1 : stato.clock.elapsedTime // da fermo sta nel prato
    const { lungo, verso, annusa } = doveCane(tempo)
    const cammina = !annusa && !fermo
    cane.current!.position.set(lungo, cammina ? 0.015 * Math.abs(Math.sin(tempo * 9)) : 0, z + PENDE * lungo)
    cane.current!.rotation.y = (verso * Math.PI) / 2
    for (let numero = 0; numero < ZAMPE.length; numero++) {
      const giro = cammina ? 0.5 * Math.sin(tempo * 9 + ZAMPE[numero].fase) : 0
      zampe.current[numero]!.rotation.x = giro
    }
    const giu = annusa && !fermo ? 0.7 + 0.08 * Math.sin(tempo * 8) : 0.06 * Math.sin(tempo * 9)
    testa.current!.rotation.x = MathUtils.damp(testa.current!.rotation.x, giu, 5, passato)
    coda.current!.rotation.z = fermo ? 0 : 0.5 * Math.sin(tempo * 11)
  })

  return (
    <group ref={cane}>
      <mesh
        geometry={tondo}
        material={ombra}
        rotation-x={-Math.PI / 2}
        position-y={0.02}
        scale={[0.8, 1.6, 1]}
      />
      <mesh geometry={pezzo('cane_corpo')} material={pelo} position={[0, 0.3, 0]} />
      <mesh ref={testa} geometry={pezzo('cane_testa')} material={pelo} position={[0, 0.4, 0.26]} />
      <mesh ref={coda} geometry={pezzo('cane_coda')} material={pelo} position={[0, 0.35, -0.2]} />
      {ZAMPE.map((zampa, numero) => (
        <mesh
          key={numero}
          ref={(maglia) => {
            zampe.current[numero] = maglia
          }}
          geometry={pezzo('cane_zampa')}
          material={pelo}
          position={[zampa.x, 0.204, zampa.z]}
        />
      ))}
    </group>
  )
}

function Gatto({ x, z, verso }: { x: number; z: number; verso: number }) {
  const pezzo = usePezzi()
  const { pelo, ombra, tondo } = useMateriali()
  const fermo = useCalma()
  const testa = useRef<Mesh>(null)
  const coda = useRef<Mesh>(null)

  useFrame((stato) => {
    const tempo = fermo ? 0 : stato.clock.elapsedTime
    // due onde lente che non vanno insieme: guarda in giro senza ripetersi
    testa.current!.rotation.y = 0.45 * Math.sin(tempo * 0.4) + 0.3 * Math.sin(tempo * 0.93)
    testa.current!.rotation.z = 0.08 * Math.sin(tempo * 0.53)
    coda.current!.rotation.y = 0.22 * Math.sin(tempo * 1.3)
  })

  return (
    <group position={[x, 0, z]} rotation-y={verso}>
      <mesh geometry={tondo} material={ombra} rotation-x={-Math.PI / 2} position-y={0.02} scale={1.1} />
      <mesh geometry={pezzo('gatto_corpo')} material={pelo} />
      <mesh ref={testa} geometry={pezzo('gatto_testa')} material={pelo} position={[0, 0.36, 0.045]} />
      <mesh ref={coda} geometry={pezzo('gatto_coda')} material={pelo} position={[0, 0.045, -0.1]} />
    </group>
  )
}

/** Il luogo non li aspetta, e se il file non arriva ne fa a meno. Sui computer lenti se ne vanno con la folla. */
export function Compagnia({ quale }: { quale: string }) {
  const extra = useExtra()
  let chi: ReactNode = null
  if (quale === 'parigi') {
    chi = <Cane z={-5.1} />
  } else if (quale === 'spagna') {
    chi = <Gatto x={5.4} z={-3.9} verso={-0.35} />
  }
  if (chi === null || !extra) {
    return null
  }
  return (
    <Riparo>
      <Suspense fallback={null}>{chi}</Suspense>
    </Riparo>
  )
}

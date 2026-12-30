// Una tela sola, fuori dallo schermo: disegna una persona alla volta e la copia nel suo posto della pagina.
import { Component, Suspense, useRef } from 'react'
import type { ReactNode } from 'react'
import { Canvas, useFrame } from '@react-three/fiber'
import type { Group } from 'three'
import type { Avatar } from './api.ts'
import { Avatar3D } from './Avatar3D.tsx'
import { scalaInFoto } from './aspetto.ts'
import { TONO_VIVIDO } from './colore.ts'
import { Inquadra, Luci } from './Scene3D.tsx'
import { VIVI_INSIEME } from './vivi.ts'
import type { Vivo } from './vivi.ts'

/** Se un modello non si carica quella persona resta una foto, le altre vanno avanti. */
class Riparo extends Component<{ children: ReactNode }, { rotto: boolean }> {
  state = { rotto: false }
  static getDerivedStateFromError() {
    return { rotto: true }
  }
  render() {
    return this.state.rotto ? null : this.props.children
  }
}

function Persone({ vivi }: { vivi: Vivo[] }) {
  const gruppi = useRef(new Map<number, Group>())
  const turno = useRef(0)

  // con la priorità 1 react-three-fiber non disegna da solo: lo facciamo qui
  useFrame(({ gl, scene, camera }) => {
    turno.current += 1
    for (let i = 0; i < vivi.length; i++) {
      // metà persone per fotogramma: 30 disegni al secondo per ognuna bastano
      const gruppo = gruppi.current.get(vivi[i].numero)
      if (i % 2 !== turno.current % 2 || gruppo === undefined || gruppo.children.length === 0) {
        continue
      }
      for (const altro of gruppi.current.values()) {
        altro.visible = altro === gruppo
      }
      gl.render(scene, camera)
      const tela = vivi[i].tela
      const penna = tela.getContext('2d')!
      penna.clearRect(0, 0, tela.width, tela.height)
      penna.drawImage(gl.domElement, 0, 0, tela.width, tela.height)
      vivi[i].disegnato()
    }
  }, 1)

  const persone = []
  for (const vivo of vivi) {
    const avatar = JSON.parse(vivo.avatar) as Avatar
    persone.push(
      <group
        key={vivo.numero}
        scale={scalaInFoto(avatar, vivo.seduto)}
        ref={(gruppo) => {
          if (gruppo === null) {
            gruppi.current.delete(vivo.numero)
          } else {
            gruppi.current.set(vivo.numero, gruppo)
          }
        }}
      >
        <Riparo>
          <Suspense fallback={null}>
            <Avatar3D
              avatar={avatar}
              seduto={vivo.seduto}
              seduta={0}
              dorme={vivo.dorme}
              attesa={vivo.attesa}
            />
          </Suspense>
        </Riparo>
      </group>,
    )
  }
  return persone
}

export default function Palco({ vivi }: { vivi: Vivo[] }) {
  return (
    <div className="studio" aria-hidden="true">
      <Canvas dpr={1} gl={{ toneMapping: TONO_VIVIDO }}>
        <Inquadra largo={1.4} alto={1.94} />
        <Luci />
        <Persone vivi={vivi.slice(0, VIVI_INSIEME)} />
      </Canvas>
    </div>
  )
}

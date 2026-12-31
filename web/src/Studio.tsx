// Lo studio fotografico: una tela fuori dallo schermo che fotografa i personaggi della fila di foto.ts.
import { Suspense, useRef, useState } from 'react'
import { useFrame } from '@react-three/fiber'
import { Avatar3D, MascotteGruppo3D } from './Avatar3D.tsx'
import { Sid3D } from './Sid3D.tsx'
import { scalaInFoto } from './aspetto.ts'
import { TONO_VIVIDO } from './colore.ts'
import { Inquadra, Luci } from './Scene3D.tsx'
import { consegnaFoto } from './foto.ts'
import type { Soggetto } from './foto.ts'
import { Prepara, TelaDiPagina } from './TelaDiPagina.tsx'

// luci e pose hanno bisogno di qualche fotogramma per mettersi a posto
const FOTOGRAMMI_DI_ATTESA = 6

/** Sta accanto al personaggio dentro Suspense: comincia a contare solo quando il modello è caricato. */
function Scatto({ chiave }: { chiave: string }) {
  const fotogrammi = useRef(0)
  useFrame(({ gl, scene, camera }) => {
    fotogrammi.current += 1
    if (fotogrammi.current === FOTOGRAMMI_DI_ATTESA) {
      gl.render(scene, camera)
      gl.domElement.toBlob((immagine) => consegnaFoto(chiave, immagine))
    }
  })
  return null
}

export default function Studio({ chiave }: { chiave: string }) {
  const soggetto = JSON.parse(chiave) as Soggetto
  const [preparata, setPreparata] = useState(false)
  return (
    <div className="studio" aria-hidden="true">
      <TelaDiPagina preparata={preparata} dpr={1} gl={{ toneMapping: TONO_VIVIDO }}>
        <Inquadra largo={1.4} alto={1.94} />
        <Luci />
        <Suspense fallback={null} key={chiave}>
          {'avatar' in soggetto && (
            <group scale={scalaInFoto(soggetto.avatar, soggetto.seduto)}>
              <Avatar3D avatar={soggetto.avatar} seduto={soggetto.seduto} seduta={0} calma />
            </group>
          )}
          {'mascotte' in soggetto && (
            <MascotteGruppo3D quale={soggetto.mascotte} livello={soggetto.livello} calma />
          )}
          {'sid' in soggetto && (
            <Sid3D livello={soggetto.sid} vestiti={soggetto.vestiti} spento={soggetto.spento} calma />
          )}
          <Prepara suPreparata={() => setPreparata(true)} />
          <Scatto chiave={chiave} />
        </Suspense>
      </TelaDiPagina>
    </div>
  )
}

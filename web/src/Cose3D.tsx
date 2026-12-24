// Le cose che compaiono da sole durante le animazioni: matita, quaderno, libro, borraccia in mano; lampadina, Z, note
// e punto di domanda sopra la testa. Il modello lo fa modelli3d/crea_modelli.py (cose.glb).
import { useEffect, useMemo } from 'react'
import { useFrame } from '@react-three/fiber'
import { useGLTF } from '@react-three/drei'
import { Euler, MathUtils, Quaternion } from 'three'
import type { Object3D } from 'three'
import type { NomeCosa } from './animazioni.ts'
import { dritto } from './corpo.ts'
import type { Pezzi } from './corpo.ts'
import { indirizzoModello } from './modelli.ts'
import type { Persona } from './regia.ts'

interface Posto {
  dove: 'mano_dx' | 'corpo' | 'busto'
  a: [number, number, number]
  inclina: number // gradi, in avanti
  grande: number
  quante: number // le Z e le note salgono una dopo l'altra
}

const POSTI: Record<NomeCosa, Posto> = {
  matita: { dove: 'mano_dx', a: [0, -0.06, 0.012], inclina: 0, grande: 1.15, quante: 1 },
  borraccia: { dove: 'mano_dx', a: [0, -0.06, 0.03], inclina: 0, grande: 1.25, quante: 1 },
  quaderno: { dove: 'corpo', a: [0, 0.5, 0.43], inclina: 16, grande: 1, quante: 1 },
  libro: { dove: 'busto', a: [0, 0.34, 0.44], inclina: -52, grande: 1, quante: 1 },
  lampadina: { dove: 'busto', a: [0.32, 1.16, 0.12], inclina: 0, grande: 1.35, quante: 1 },
  domanda: { dove: 'busto', a: [0.36, 1.2, 0.12], inclina: 0, grande: 1.2, quante: 1 },
  zeta: { dove: 'busto', a: [-0.3, 0.98, 0.2], inclina: 0, grande: 1.2, quante: 3 },
  nota_musicale: { dove: 'busto', a: [0.4, 0.86, 0.2], inclina: 0, grande: 1.2, quante: 2 },
}

const NOMI = Object.keys(POSTI) as NomeCosa[]
const SALITA = 0.42 // metri: di quanto salgono Z e note prima di sparire

/** Attacca le cose ai pezzi della persona e mostra quelle della figura di adesso. */
export function Cose({ pezzi, persona }: { pezzi: Pezzi; persona: Persona }) {
  const { scene } = useGLTF(indirizzoModello('cose'), false)

  const copie = useMemo(() => {
    const tutte: Record<string, Object3D[]> = {}
    for (const nome of NOMI) {
      tutte[nome] = []
      for (let numero = 0; numero < POSTI[nome].quante; numero++) {
        const copia = scene.getObjectByName(nome)!.clone(true)
        copia.scale.setScalar(0.001)
        copia.visible = false
        copia.traverse((nodo) => {
          nodo.castShadow = true
        })
        tutte[nome].push(copia)
      }
    }
    return tutte
  }, [scene])

  useEffect(() => {
    for (const nome of NOMI) {
      for (const copia of copie[nome]) {
        pezzi[POSTI[nome].dove].add(copia)
      }
    }
    return () => {
      for (const nome of NOMI) {
        for (const copia of copie[nome]) {
          copia.removeFromParent()
        }
      }
    }
  }, [copie, pezzi])

  useFrame(({ clock }, passati) => {
    const figura = persona.adesso
    const lato = persona.allo_specchio ? -1 : 1
    const quota = 1 - Math.exp(-14 * Math.min(passati, 0.1))
    for (const nome of NOMI) {
      const posto = POSTI[nome]
      const siVede = figura.cose.includes(nome)
      for (let numero = 0; numero < posto.quante; numero++) {
        const copia = copie[nome][numero]
        if (!siVede && !copia.visible) {
          continue
        }
        let grande = siVede ? posto.grande : 0
        copia.position.set(posto.a[0], posto.a[1], posto.a[2])
        copia.rotation.set(MathUtils.degToRad(posto.inclina), 0, 0)
        if (posto.dove === 'mano_dx') {
          const [avanti, fianco, gira] = figura.cosa
          const verso = new Euler(
            MathUtils.degToRad(avanti),
            MathUtils.degToRad(gira),
            MathUtils.degToRad(-fianco),
            'YZX',
          )
          copia.quaternion.copy(dritto(pezzi, 'dx')).multiply(new Quaternion().setFromEuler(verso))
        } else if (posto.quante > 1) {
          // sale, ondeggia, cresce e sparisce; poi ricomincia
          const giro = (clock.elapsedTime * 0.45 + numero / posto.quante) % 1
          const fuori = Math.sign(posto.a[0]) // si allontana dalla testa
          copia.position.x = lato * (posto.a[0] + fuori * giro * 0.2 + Math.sin(giro * 9) * 0.03)
          copia.position.y += giro * SALITA
          copia.rotation.z = Math.sin(giro * 9 + numero) * 0.25
          grande *= Math.sin(giro * Math.PI) * (0.7 + giro * 0.8)
        } else if (posto.dove === 'busto' && nome !== 'libro') {
          copia.position.x *= lato
          copia.position.y += Math.sin(clock.elapsedTime * 5) * 0.012
        }
        copia.scale.setScalar(Math.max(0.001, MathUtils.lerp(copia.scale.x, grande, quota)))
        copia.visible = siVede || copia.scale.x > 0.03
      }
    }
  })
  return null
}

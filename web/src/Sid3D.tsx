// Sid, la fiamma che cresce con la streak. Quando nessuno gli chiede niente fa piccole cose tranquille, e mentre si
// studia legge anche lui. A streak persa è tutto grigio; chi non ne ha mai avuta una lo trova azzurro, che dorme.
import { useDeferredValue, useEffect, useMemo, useRef } from 'react'
import { useFrame } from '@react-three/fiber'
import { useGLTF } from '@react-three/drei'
import { MathUtils } from 'three'
import type { Gesto } from './animazioni.ts'
import type { VestitiSid } from './api.ts'
import { vesteCompleto } from './completi.ts'
import type { Pezzi } from './corpo.ts'
import { EffettoSid } from './EffettoSid.tsx'
import { coloraFiamma, ingrigia, muoviAurora } from './fiamma.ts'
import { indirizzoModello } from './modelli.ts'
import { copia, liberaOssa, trovaPezzi } from './montaggio.ts'
import { dondola, fermati, giraVerso, muoviBocca, POSE, vivi } from './pose.ts'
import type { Posa } from './pose.ts'
import { useCalma } from './schermo.ts'

function statoDi(livello: number): string {
  if (livello === 0) return 'assonnato'
  if (livello <= 3) return 'allegro'
  return 'sgargiante'
}

// ---------- I vestiti ----------

// Occhiali, sciarpa, cravatta e fiocco sono fatti per le persone: qui a che osso di Sid si attaccano, dove e quanto grandi.
// Da addormentato è un altro modello, con la testa più tonda e più bassa
interface Aggancio {
  osso: 'testa' | 'busto'
  dove: [number, number, number]
  grande: number
}
const DA_SVEGLIO: Record<string, Aggancio> = {
  occhiali: { osso: 'testa', dove: [0, 0.218, 0.088], grande: 0.72 },
  sciarpa: { osso: 'busto', dove: [0, -0.085, 0], grande: 0.95 },
  cravatta: { osso: 'busto', dove: [0, -0.07, -0.05], grande: 1 },
  fiocco: { osso: 'testa', dove: [0, 0.2, 0.045], grande: 0.9 },
}
const DA_ADDORMENTATO: Record<string, Aggancio> = {
  occhiali: { osso: 'testa', dove: [0, 0.252, 0.05], grande: 0.68 },
  sciarpa: { osso: 'busto', dove: [0, -0.06, 0], grande: 0.9 },
  cravatta: { osso: 'busto', dove: [0, -0.06, -0.03], grande: 1 },
  fiocco: { osso: 'testa', dove: [0, 0.17, 0.02], grande: 0.85 },
}

// Gli stili cambiano la testa di Sid sveglio: ognuno è un modello a parte. La faccia lì sta più in fuori: `avanti` dice
// di quanti metri si spostano occhiali e fiocco
interface Stile {
  modello: string
  avanti: Record<string, number>
}
const STILI: Record<string, Stile> = {
  stile_strati: { modello: '_strati', avanti: { occhiali: 0.092, fiocco: 0.12 } },
  stile_selvaggio: { modello: '_selvaggio', avanti: { occhiali: 0.026, fiocco: 0.048 } },
}
const AL_SUO_POSTO: Record<string, number> = {}

/** Sid con i suoi colori e i suoi accessori addosso. */
function useSid(stato: string, vestiti: VestitiSid): Pezzi {
  const { stile, fiamma, viso, corpo, testa, pantaloncini, scarpe } = vestiti
  const accessori: string[] = []
  let modello = 'mascotte_' + stato
  let avanti = AL_SUO_POSTO
  if (stile !== undefined && stato !== 'assonnato') {
    modello += STILI[stile].modello
    avanti = STILI[stile].avanti
  }
  const indirizzi = [indirizzoModello(modello)]
  for (const id of [viso, corpo, testa]) {
    if (id !== undefined) {
      accessori.push(id)
      indirizzi.push(indirizzoModello(id))
    }
  }
  const elenco = accessori.join() // un testo, così si capisce se è cambiato
  const modelli = useGLTF(indirizzi, false)
  const pezzi = useMemo(() => {
    const sid = copia(modelli[0].scene, {})
    const trovati = trovaPezzi(sid)
    if (stato !== 'assonnato') {
      coloraFiamma(sid, fiamma ?? stato)
    }
    vesteCompleto(sid, pantaloncini, scarpe)
    const agganci = stato === 'assonnato' ? DA_ADDORMENTATO : DA_SVEGLIO
    for (let numero = 1; numero < modelli.length; numero++) {
      const tipo = elenco.split(',')[numero - 1].split('_')[0] // tutti gli occhiali stanno allo stesso posto
      const { osso, dove, grande } = agganci[tipo]
      const accessorio = copia(modelli[numero].scene, {})
      accessorio.position.set(...dove)
      accessorio.position.z += avanti[tipo] ?? 0
      accessorio.scale.setScalar(grande)
      trovati[osso].add(accessorio)
    }
    return { ...trovati, corpo: sid } as Pezzi
  }, [modelli, stato, fiamma, elenco, avanti, pantaloncini, scarpe])
  useEffect(() => () => liberaOssa(pezzi.corpo), [pezzi])
  return pezzi
}

// ---------- Le pose ----------

// La testa di Sid è larga: con le braccia più dritte di così le mani ci entrano
const FESTEGGIA: Posa = {
  braccio_dx: { x: -20, y: 103, allunga: 1.25 },
  braccio_sx: { x: -20, y: -103, allunga: 1.25 },
  testa: { x: -6 },
}
const DORME: Posa = {
  gamba_sx: { x: -86, z: 16 },
  gamba_dx: { x: -86, z: -16 },
  braccio_sx: { x: -46, z: -30 },
  braccio_dx: { x: -46, z: 30 },
  testa: { x: 8, y: 9 },
}
const LEGGE: Posa = {
  gamba_sx: { x: -84, z: 20 },
  gamba_dx: { x: -84, z: -20 },
  braccio_sx: { x: -58, z: -16 },
  braccio_dx: { x: -58, z: 16 },
  testa: { x: 13 },
}

/** Una cosa piccola che fa ogni tanto: tiene la posa per un po', poi torna com'era. */
interface Attesa {
  secondi: number
  posa: Posa
  occhiChiusi?: boolean
}

const IN_PIEDI: Attesa[] = [
  { secondi: 2.6, posa: { testa: { z: 26, y: 4 }, busto: { z: 7 } } }, // guarda da una parte
  { secondi: 2.6, posa: { testa: { z: -26, y: -4 }, busto: { z: -7 } } },
  { secondi: 2.2, posa: { testa: { x: -13 } } }, // guarda in alto
  { secondi: 2.4, posa: { testa: { y: 11 }, busto: { y: 3 } } }, // piega la testa, curioso
  { secondi: 2.2, posa: { ...FESTEGGIA, busto: { x: -5 } }, occhiChiusi: true }, // si stiracchia
]
const CHE_LEGGE: Attesa[] = [
  { secondi: 2.8, posa: { testa: { x: 13, z: 9 } } }, // una pagina
  { secondi: 2.8, posa: { testa: { x: 13, z: -9 } } }, // l'altra
  { secondi: 0.7, posa: { braccio_dx: { x: -72, z: 40 } } }, // gira pagina
  { secondi: 2.4, posa: { testa: { x: -7, y: 7 } } }, // ci pensa
  { secondi: 0.6, posa: { testa: { x: 22 } } }, // ha capito
  { secondi: 1.8, posa: { testa: { x: 6, z: 24 } } }, // dà un'occhiata a chi studia con lui
]
const PAUSA = [2.5, 6] // secondi tra una e l'altra

/** Quella di adesso e quando finisce; null durante la pausa. */
interface Memoria {
  fa: Attesa | null
  finoA: number
}

function cosaFa(memoria: Memoria, scelte: Attesa[], tempo: number): Attesa | null {
  if (tempo < memoria.finoA) {
    return memoria.fa
  }
  if (memoria.fa === null) {
    memoria.fa = scelte[Math.floor(Math.random() * scelte.length)]
    memoria.finoA = tempo + memoria.fa.secondi
  } else {
    memoria.fa = null
    memoria.finoA = tempo + MathUtils.randFloat(PAUSA[0], PAUSA[1])
  }
  return memoria.fa
}

// ---------- Sid ----------

const POLLICE_SU = 0.58 // quanto gira la mano per ogni grado del braccio che sale: il pollice finisce in alto
const SVELTO = 11 // quanto in fretta arriva a una posa: i gesti
const PIANO = 3.5 // le cose tranquille
const SUBITO = 1000

const NUDO: VestitiSid = {}

interface Proprieta {
  livello: number // da 0 a 5, da GET /progressi
  vestiti?: VestitiSid
  spento?: boolean // ha perso la streak
  gesto?: Gesto | null
  studia?: boolean // seduto per terra a leggere
  calma?: boolean
}

export function Sid3D({ vestiti = NUDO, studia, calma, ...chiesto }: Proprieta) {
  // quando si sveglia cambia modello: finché quello nuovo non è arrivato resta com'era, se no sparirebbe
  const livello = useDeferredValue(chiesto.livello)
  const spento = useDeferredValue(chiesto.spento)
  const gesto = useDeferredValue(chiesto.gesto)
  const stato = statoDi(livello)
  const pezzi = useSid(stato, vestiti)
  const fermo = useCalma() || calma === true
  const dorme = livello === 0
  const seduto = dorme || (studia === true && gesto !== 'festeggia') // la festa si fa in piedi
  const legge = seduto && !dorme && !gesto
  const memoria = useRef<Memoria>({ fa: null, finoA: 2 })

  useEffect(() => {
    if (spento === true) {
      return ingrigia(pezzi.corpo)
    }
  }, [pezzi, spento])

  useFrame(({ clock }, passati) => {
    const tempo = clock.elapsedTime
    let posa: Posa = POSE.in_piedi
    let rapidita = fermo ? SUBITO : SVELTO
    let occhiChiusi = false
    if (dorme) {
      posa = DORME
    } else if (seduto) {
      posa = LEGGE
    }
    if (gesto === 'festeggia' && !dorme) {
      posa = { ...posa, ...FESTEGGIA }
    } else if (gesto) {
      posa = { ...posa, ...POSE[gesto] }
    } else if (!fermo && !dorme) {
      const attesa = cosaFa(memoria.current, studia === true ? CHE_LEGGE : IN_PIEDI, tempo)
      rapidita = PIANO
      if (attesa !== null) {
        posa = { ...posa, ...attesa.posa }
        occhiChiusi = attesa.occhiChiusi === true
      }
    }
    if (!fermo && !dorme) {
      // più la streak è alta, più è vivace; mentre si studia dondola appena
      const quanto = studia === true ? 0.8 : 1.5 + livello * 0.7
      posa = dondola(posa, 'busto', Math.sin(tempo * 2.2) * quanto)
      posa = dondola(posa, 'testa', Math.sin(tempo * 2.2 + 0.8) * quanto * 1.6)
    }
    if (gesto === 'saluta' && !fermo) {
      posa = dondola(posa, 'braccio_dx', Math.sin(tempo * 10) * 13)
    }
    if (vestiti.fiamma === 'fiamma_aurora' && !fermo) {
      muoviAurora(tempo)
    }
    giraVerso(pezzi, posa, Math.min(passati, 0.1), rapidita)
    pezzi.mano_sx.rotation.y = pezzi.braccio_sx.rotation.z * POLLICE_SU
    pezzi.mano_dx.rotation.y = pezzi.braccio_dx.rotation.z * POLLICE_SU
    muoviBocca(pezzi, !dorme && !legge && (livello > 3 || gesto) ? 0.7 : 0)
    if (pezzi.fiamma !== undefined) {
      // due onde che non vanno mai a tempo: guizza, non dondola
      const quanto = fermo ? 0 : 1
      pezzi.fiamma.rotation.z = (Math.sin(tempo * 3.1) * 0.05 + Math.sin(tempo * 5.3) * 0.03) * quanto
      pezzi.fiamma.scale.y = 1 + Math.sin(tempo * 6.7) * 0.04 * quanto
    }
    if (fermo) {
      fermati(pezzi)
    } else {
      const respiro = dorme ? Math.sin(tempo * 1.1) * 0.02 : Math.sin(tempo * 1.9) * 0.008
      vivi(pezzi, tempo, respiro, 0, gesto === 'festeggia' && !dorme)
    }
    if (seduto && !dorme) {
      pezzi.corpo.position.y -= 0.05 // fin sul cuscino
    }
    if (occhiChiusi) {
      pezzi.occhi.scale.y = 0.1
    }
  })

  return (
    <>
      <primitive object={pezzi.corpo} dispose={null} />
      {vestiti.effetto !== undefined && (
        <EffettoSid quale={vestiti.effetto} spento={spento === true} fermo={fermo} />
      )}
      {legge && <Libro />}
      {seduto && (
        <mesh position={[0, 0.09, 0]} scale={[0.36, 0.09, 0.33]} castShadow receiveShadow>
          <sphereGeometry args={[1, 40, 24]} />
          <meshStandardMaterial color={spento === true ? '#DCDCDC' : '#EBDCC2'} roughness={0.8} />
        </mesh>
      )}
    </>
  )
}

/** Lo stesso libro delle persone, aperto davanti a lui. */
function Libro() {
  const { scene } = useGLTF(indirizzoModello('cose'), false)
  const libro = useMemo(() => scene.getObjectByName('libro')!.clone(true), [scene])
  return (
    <group position={[0, 0.37, 0.36]} rotation={[MathUtils.degToRad(-42), 0, 0]} scale={0.9}>
      <primitive object={libro} dispose={null} />
    </group>
  )
}

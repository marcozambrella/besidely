// Pantaloncini e scarpe di Sid, venduti insieme e poi messi come si vuole. Non sono modelli: i pantaloncini si dipingono
// sulla sua pelle, che lì si gonfia appena. Così seguono le gambe in ogni posa e non si bucano mai.
import { Color, Vector3 } from 'three'
import type { Mesh, MeshStandardMaterial, Object3D, SkinnedMesh } from 'three'

interface Completo {
  stoffa: string
  riga: string
  scarpa: string
}

const COMPLETI: Record<string, Completo> = {
  completo_oceano: { stoffa: '#1f7ac8', riga: '#d3f0ff', scarpa: '#1f7ac8' },
  completo_bosco: { stoffa: '#3a8a4c', riga: '#f6e9b4', scarpa: '#7a5230' },
  completo_bacche: { stoffa: '#b8326f', riga: '#ffd0e0', scarpa: '#7d2a7a' },
  completo_notte: { stoffa: '#2a2f63', riga: '#ffcf4a', scarpa: '#1b1d3c' },
}

// Metri, contando dalle anche: dove finiscono i pantaloncini e dove comincia la cintura
const ORLO = -0.125
const VITA = 0.08
const GONFIA = 0.011 // metri: lo spessore della stoffa

const DOVE_VERTICE = `#include <begin_vertex>
  vAlto = position.y * metri + anche;
  float braccia = 0.0;
  for (int osso = 0; osso < 4; osso++) {
    if (skinIndex[osso] > 0.5 && skinIndex[osso] < 4.5) braccia += skinWeight[osso]; // l'ordine è quello di crea_sid.py
  }
  vGambe = 1.0 - braccia;
  float coperto = smoothstep(orlo - 0.012, orlo, vAlto) * smoothstep(vita + 0.012, vita, vAlto) * step(0.5, vGambe);
  transformed += normalize(normal) * coperto * gonfia / metri;`

const DOVE_PUNTO = `
  float morbido = fwidth(vAlto);
  float stoffaQui = smoothstep(orlo - morbido, orlo + morbido, vAlto) * smoothstep(vita + morbido, vita - morbido, vAlto);
  stoffaQui *= smoothstep(0.45, 0.55, vGambe);
  float rigaQui = smoothstep(orlo + 0.026, orlo + 0.02, vAlto) * smoothstep(orlo + 0.006, orlo + 0.012, vAlto);
  rigaQui += smoothstep(vita - 0.03, vita - 0.024, vAlto);
  diffuseColor.rgb = mix(diffuseColor.rgb, mix(stoffa, riga, rigaQui), stoffaQui);
#include <alphatest_fragment>`

const materiali = new Map<string, MeshStandardMaterial>()

/** Il materiale che aveva, con in più il disegno di `prepara`. Se ne fa uno solo per ogni combinazione. */
function ridipinto(
  materiale: MeshStandardMaterial,
  quale: string,
  prepara: (programma: Parameters<MeshStandardMaterial['onBeforeCompile']>[0]) => void,
): MeshStandardMaterial {
  const chiave = materiale.uuid + quale
  let mio = materiali.get(chiave)
  if (mio === undefined) {
    mio = materiale.clone()
    const prima = materiale.onBeforeCompile // le stelle della fiamma restano
    mio.onBeforeCompile = (programma, scheda) => {
      prima(programma, scheda)
      prepara(programma)
    }
    const chiavePrima = materiale.customProgramCacheKey()
    mio.customProgramCacheKey = () => quale.split('_')[0] + ' ' + chiavePrima
    materiali.set(chiave, mio)
  }
  return mio
}

function conPantaloncini(pelle: SkinnedMesh, id: string): MeshStandardMaterial {
  const { stoffa, riga } = COMPLETI[id]
  // nel file i punti non sono in metri: quanto vale uno lo dice l'osso del busto, che è il primo e sta alle anche
  const busto = pelle.skeleton.boneInverses[0]
  return ridipinto(pelle.material as MeshStandardMaterial, 'pantaloncini_' + id, (programma) => {
    Object.assign(programma.uniforms, {
      stoffa: { value: new Color(stoffa) },
      riga: { value: new Color(riga) },
      orlo: { value: ORLO },
      vita: { value: VITA },
      gonfia: { value: GONFIA },
      metri: { value: new Vector3().setFromMatrixScale(busto).x },
      anche: { value: new Vector3().setFromMatrixPosition(busto).y },
    })
    const comuni =
      '#include <common>\nvarying float vAlto;\nvarying float vGambe;\nuniform float orlo;\nuniform float vita;'
    programma.vertexShader = programma.vertexShader
      .replace(
        '#include <common>',
        comuni + '\nuniform float gonfia;\nuniform float metri;\nuniform float anche;',
      )
      .replace('#include <begin_vertex>', DOVE_VERTICE)
    programma.fragmentShader = programma.fragmentShader
      .replace('#include <common>', comuni + '\nuniform vec3 stoffa;\nuniform vec3 riga;')
      .replace('#include <alphatest_fragment>', DOVE_PUNTO)
      // sotto la stoffa le crepe della lava non fanno luce
      .replace(
        '#include <lights_physical_fragment>',
        'totalEmissiveRadiance *= 1.0 - stoffaQui;\n#include <lights_physical_fragment>',
      )
  })
}

const SUOLA = 0.042 // metri: fin lì la scarpa resta chiara

function conScarpe(scarpa: Mesh, terra: number, id: string): MeshStandardMaterial {
  const suola = (terra + SUOLA - scarpa.position.y) / scarpa.scale.y
  return ridipinto(scarpa.material as MeshStandardMaterial, 'scarpe_' + id, (programma) => {
    programma.uniforms.scarpa = { value: new Color(COMPLETI[id].scarpa) }
    programma.uniforms.suola = { value: suola }
    programma.vertexShader = programma.vertexShader
      .replace('#include <common>', '#include <common>\nvarying float vSopra;\nuniform float suola;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvSopra = position.y - suola;')
    programma.fragmentShader = programma.fragmentShader
      .replace('#include <common>', '#include <common>\nvarying float vSopra;\nuniform vec3 scarpa;')
      .replace(
        '#include <alphatest_fragment>',
        'if (vSopra > 0.0) diffuseColor.rgb = scarpa;\n#include <alphatest_fragment>',
      )
  })
}

/** Gli mette pantaloncini e scarpe, anche di due completi diversi. */
export function vesteCompleto(sid: Object3D, pantaloncini?: string, scarpe?: string) {
  const terra = -sid.getObjectByName('gamba_sx')!.position.y // vista dalle gambe, a cui sono attaccate le scarpe
  sid.traverse((nodo) => {
    const maglia = nodo as Mesh
    if (!maglia.isMesh) {
      return
    }
    const nome = (maglia.material as MeshStandardMaterial).name
    if (nome === 'dettagli' && scarpe !== undefined) {
      maglia.material = conScarpe(maglia, terra, scarpe)
    } else if (maglia.parent!.name === 'pelle' && pantaloncini !== undefined) {
      maglia.material = conPantaloncini(maglia as SkinnedMesh, pantaloncini)
    } else if (nome === 'corpo_gambe' && pantaloncini !== undefined) {
      // da addormentato le gambe sono un pezzo solo, quasi tutto nascosto dai piedi
      const gambe = ridipinto(maglia.material as MeshStandardMaterial, 'gambe_' + pantaloncini, () => {})
      gambe.color.set(COMPLETI[pantaloncini].stoffa)
      maglia.material = gambe
    }
  })
}

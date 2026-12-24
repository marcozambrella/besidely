// La festa a tutto schermo per le cose più rare, uguale nella pesca e nei pacchetti.
// I leggendari hanno tutti la stessa: lo schermo si riempie d'oro fuso. Ogni segreto ha la sua, in SCENE_SEGRETE.
import { useEffect, useRef } from 'react'
import type { ReactNode } from 'react'
import type { Oggetto } from './api.ts'
import { FotoOggetto } from './Pezzi.tsx'
import { useCalma } from './schermo.ts'
import { RARITA } from './testi.ts'
import './Trionfo.css'

export function Trionfo({ oggetto, chiudi }: { oggetto: Oggetto; chiudi: () => void }) {
  const finestra = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    finestra.current!.showModal()
  }, [])

  const scritta = RARITA[oggetto.rarita].nome
  let nome = 'oro'
  let scena: ReactNode = <OroFuso />
  if (oggetto.rarita === 'segreto') {
    nome = oggetto.id
    scena = SCENE_SEGRETE[oggetto.id]
  }
  return (
    <dialog ref={finestra} className="trionfo" data-scena={nome} aria-label={scritta} onClose={chiudi}>
      <div className="sfondo" aria-hidden="true">
        {scena}
      </div>
      <div className="premio">
        <div className="medaglia">
          <FotoOggetto oggetto={oggetto} />
        </div>
        <h2>
          <span className="nascosto">{scritta}</span>
          <span className="lettere" aria-hidden="true">
            {scritta.split('').map((lettera, posto) => (
              <span key={posto} style={{ '--posto': posto } as React.CSSProperties}>
                {lettera}
              </span>
            ))}
          </span>
        </h2>
        <p>{oggetto.nome}</p>
        <button className="bottone chiaro" autoFocus onClick={() => finestra.current!.close()}>
          Continue
        </button>
      </div>
    </dialog>
  )
}

// ---------- I leggendari: oro fuso ----------

const VERTICI = `#version 300 es
in vec2 angolo;
void main() { gl_Position = vec4(angolo, 0.0, 1.0); }`

// Una superficie di metallo liquido: macchie che si deformano a vicenda, e una luce che ne segue le pendenze.
// "quota" dice quanto è salito l'oro: 0 = niente, 1 = tutto lo schermo
const PUNTI = `#version 300 es
precision highp float;
uniform vec2 misura;
uniform float tempo;
uniform float quota;
out vec4 colore;

float caso(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float macchie(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(caso(i), caso(i + vec2(1, 0)), f.x), mix(caso(i + vec2(0, 1)), caso(i + vec2(1, 1)), f.x), f.y);
}
float strati(vec2 p) {
  return macchie(p) * 0.55 + macchie(p * 2.1 + 7.0) * 0.3 + macchie(p * 4.3 + 3.0) * 0.15;
}
float altezza(vec2 p) {
  vec2 storta = vec2(strati(p + tempo * 0.12), strati(p + 5.2 - tempo * 0.1));
  return strati(p * 0.9 + storta * 2.4);
}
void main() {
  vec2 p = gl_FragCoord.xy / misura.y * 2.6;
  float passo = 0.03;
  float h = altezza(p);
  vec3 pendenza = normalize(vec3(h - altezza(p + vec2(passo, 0)), h - altezza(p + vec2(0, passo)), 0.055));
  float luce = dot(pendenza, normalize(vec3(-0.5, 0.7, 0.6)));
  float lampo = pow(max(0.0, dot(pendenza, normalize(vec3(-0.25, 0.45, 0.9)))), 26.0);

  vec3 oro = mix(vec3(0.33, 0.16, 0.02), vec3(0.93, 0.62, 0.12), smoothstep(-0.35, 0.65, luce));
  oro = mix(oro, vec3(1.0, 0.86, 0.42), smoothstep(0.55, 1.0, luce));
  oro += vec3(1.0, 0.9, 0.62) * lampo * 0.75;

  // il bordo dell'oro che sale: onde larghe, e una riga chiara dove finisce
  float x = gl_FragCoord.x / misura.x;
  float su = quota * 1.25 - 0.12;
  su += sin(x * 7.0 + tempo * 2.6) * 0.035 + sin(x * 15.0 - tempo * 3.4) * 0.016;
  float sotto = su - gl_FragCoord.y / misura.y;
  oro += vec3(1.0, 0.85, 0.5) * smoothstep(0.05, 0.0, sotto) * 0.9;
  float copre = smoothstep(0.0, 0.006, sotto);
  colore = vec4(oro * copre, copre);
}`

const SECONDI_SALITA = 1.5

function OroFuso() {
  const tela = useRef<HTMLCanvasElement>(null)
  const calma = useCalma()
  useEffect(() => {
    const disegna = preparaOro(tela.current!)
    if (disegna === null) {
      return // senza grafica resta l'oro fermo di Trionfo.css
    }
    if (calma) {
      disegna(4, 1)
      return
    }
    let prossimo = 0
    const inizio = performance.now()
    function avanti(adesso: number) {
      const secondi = Math.max(0, adesso - inizio) / 1000
      const salita = Math.min(secondi / SECONDI_SALITA, 1)
      disegna!(secondi, 1 - (1 - salita) ** 3)
      prossimo = requestAnimationFrame(avanti)
    }
    prossimo = requestAnimationFrame(avanti)
    return () => cancelAnimationFrame(prossimo)
  }, [calma])

  const pagliuzze = []
  for (let numero = 0; numero < 26; numero++) {
    pagliuzze.push(<i key={numero} style={{ '--numero': numero } as React.CSSProperties} />)
  }
  return (
    <>
      <canvas ref={tela} />
      <div className="pagliuzze">{pagliuzze}</div>
    </>
  )
}

/** Prepara la tela e restituisce la funzione che disegna un istante. null se il browser non ha la grafica. */
function preparaOro(tela: HTMLCanvasElement): ((tempo: number, quota: number) => void) | null {
  const gl = tela.getContext('webgl2', { premultipliedAlpha: true })
  if (gl === null) {
    return null
  }
  const programma = gl.createProgram()
  for (const [tipo, testo] of [
    [gl.VERTEX_SHADER, VERTICI],
    [gl.FRAGMENT_SHADER, PUNTI],
  ] as [number, string][]) {
    const pezzo = gl.createShader(tipo)!
    gl.shaderSource(pezzo, testo)
    gl.compileShader(pezzo)
    gl.attachShader(programma, pezzo)
  }
  gl.linkProgram(programma)
  if (!gl.getProgramParameter(programma, gl.LINK_STATUS)) {
    return null
  }
  gl.useProgram(programma)
  // un triangolo solo, più grande dello schermo
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer())
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW)
  const angolo = gl.getAttribLocation(programma, 'angolo')
  gl.enableVertexAttribArray(angolo)
  gl.vertexAttribPointer(angolo, 2, gl.FLOAT, false, 0, 0)

  return (tempo, quota) => {
    // a metà dei punti: è morbido lo stesso, e i telefoni lenti ce la fanno
    const largo = Math.ceil(tela.clientWidth / 2)
    const alto = Math.ceil(tela.clientHeight / 2)
    if (tela.width !== largo || tela.height !== alto) {
      tela.width = largo
      tela.height = alto
      gl.viewport(0, 0, largo, alto)
    }
    gl.uniform2f(gl.getUniformLocation(programma, 'misura'), largo, alto)
    gl.uniform1f(gl.getUniformLocation(programma, 'tempo'), tempo)
    gl.uniform1f(gl.getUniformLocation(programma, 'quota'), quota)
    gl.drawArrays(gl.TRIANGLES, 0, 3)
  }
}

// ---------- I segreti: ognuno ha la sua scena ----------
// La chiave è l'id nel catalogo. Le scene si muovono con Trionfo.css: con "Less motion" si vede l'ultimo istante.

const SCENE_SEGRETE: Record<string, ReactNode> = {
  banner_eclissi: <Eclissi />,
  banner_scarabocchi: <Scarabocchi />,
  banner_balena: <Balena />,
}

/** È giorno, la luna copre il sole, e restano le stelle e la corona di luce. */
function Eclissi() {
  return (
    <>
      <div className="stelle" />
      <div className="corona-solare" />
      <div className="disco-sole" />
      <div className="luna" />
      <div className="diamante" />
    </>
  )
}

// disegnati a penna su un foglio di quaderno, nell'ordine in cui compaiono
const TRATTI = [
  'M70 120c18-26 52-26 62 2s-22 44-42 32-14-38 6-36 16 22 4 22',
  'M210 70l12 26 28 3-21 19 6 28-25-14-25 14 6-28-21-19 28-3z',
  'M330 150c0-30 46-30 46 0s-46 30-46 0M312 162c30 14 66 2 84-24',
  'M700 96c-22 0-22 32 0 32h62c24 0 24-36 0-34-4-28-44-30-48-4-6-4-12 0-14 6',
  'M860 200l22-44 22 44M868 186h28M930 156v44M912 178h36M960 156v44c34 2 34-24 0-24M960 176c28 0 28-22 0-20',
  'M90 470c0-40 60-40 60 0v44H90zM90 480l-14-26M150 480l14-26M108 482v4M132 482v4M110 498c6 6 14 6 20 0',
  'M60 330c40-30 60 30 100 0s60 30 100 0',
  'M880 420h84v64h-84zM880 440h84M902 412v16M942 412v16M898 462l12 12 28-22',
  'M760 520c30-50 60 20 90-30M760 520l6-22M760 520l22-4',
  'M250 540l40-70 40 70zM290 470v70M250 540l40-24 40 24',
  // in mezzo, dove si vedono anche dal telefono
  'M402 62l8 17 19 2-14 13 4 19-17-10-17 10 4-19-14-13 19-2z',
  'M560 58c-14 0-14 20 0 20h38c16 0 16-22 0-22-3-18-28-20-31-3',
  'M420 552a26 26 0 1 0 .1 0M411 572v3M429 572v3M408 586c7 8 17 8 24 0',
  'M560 590c18-34 40 14 62-22M622 568l-16 0M622 568l-2 16',
]
const RAZZO = [
  'M500 190c44 40 54 108 40 176h-80c-14-68-4-136 40-176z',
  'M500 250a22 22 0 1 0 .1 0M460 320l-36 40 4 44 34-26M540 320l36 40-4 44-34-26',
]
const FIAMMA_RAZZO = 'M474 372c-10 40 10 44 6 78 16-14 18-26 20-44 4 22 8 30 22 44-4-34 14-40 4-78'

/** Un foglio di quaderno si riempie di disegni a penna, e il razzo parte. */
function Scarabocchi() {
  return (
    <svg viewBox="0 0 1000 620" preserveAspectRatio="xMidYMid slice">
      <g className="tratti">
        {TRATTI.map((tratto, posto) => (
          <path key={posto} d={tratto} pathLength="1" style={{ '--posto': posto } as React.CSSProperties} />
        ))}
      </g>
      <g className="razzo">
        <path className="carta-razzo" d={RAZZO[0]} />
        {RAZZO.map((tratto) => (
          <path key={tratto} d={tratto} pathLength="1" />
        ))}
        <path className="fiamma-razzo" d={FIAMMA_RAZZO} />
      </g>
    </svg>
  )
}

/** Il laghetto sale e copre lo schermo: sotto è profondissimo, e passa qualcuno di enorme. */
function Balena() {
  const bolle = []
  for (let numero = 0; numero < 16; numero++) {
    bolle.push(<i key={numero} style={{ '--numero': numero } as React.CSSProperties} />)
  }
  return (
    <div className="abisso">
      <div className="raggi-sommersi" />
      <svg className="balena" viewBox="0 0 1000 420">
        <path
          className="corpo-balena"
          d="M20 232C40 130 190 62 380 60c200-2 330 70 440 130 40 22 74 10 100-34 16-28 52-40 66-24 10 14-8 44-34 66 32 6 56 28 48 44-10 18-60 14-96-10-60 60-190 112-380 118C260 358 8 340 20 232Z"
        />
        <path
          className="pancia-balena"
          d="M26 262c60 30 190 44 330 30 90-8 170-6 230 6-60 32-150 50-268 52C170 352 50 330 26 262Z"
        />
        <path
          className="pieghe"
          d="M70 292c80 24 200 30 320 16M104 314c70 16 170 20 270 8M150 332c50 8 110 10 180 4"
        />
        <path className="pinna" d="M360 270c60 20 110 66 120 120-60 0-130-40-152-104Z" />
        <g className="occhio">
          <ellipse cx="214" cy="214" rx="17" ry="17" fill="#f7f0dc" />
          <circle cx="217" cy="214" r="9" fill="#0b1626" />
          <circle cx="213" cy="209" r="3.4" fill="#fff" />
        </g>
        <path className="sorriso" d="M34 254c50 14 110 10 150-14" />
      </svg>
      <div className="bolle">{bolle}</div>
    </div>
  )
}

// I colori accesi di tutte le scene 3D, scelti da Marco il 29 dicembre. Ogni <Canvas> usa `TONO_VIVIDO`.
// È l'ultimo passo del disegno, dentro la scheda grafica: non costa fotogrammi. three.js lascia apposta
// `CustomToneMapping` da riscrivere. I filtri per chi confonde i colori vengono dopo, sulla pagina.
import { CustomToneMapping, ShaderChunk } from 'three'

export const TONO_VIVIDO = CustomToneMapping

const VIVIDO = /* glsl */ `
float luminoso( vec3 c ) { return dot( c, vec3( 0.299, 0.587, 0.114 ) ); }

// quanto somiglia a una pelle, chiara o scura: tinta tra il rosso e l'arancio. Lì si ritocca molto meno
float sembraPelle( vec3 c ) {
  float distanza = c.r - c.b;
  float tinta = ( c.g - c.b ) / max( distanza, 0.001 );
  return smoothstep( 0.12, 0.28, tinta ) * ( 1.0 - smoothstep( 0.62, 0.8, tinta ) ) * smoothstep( 0.02, 0.08, distanza );
}

vec3 CustomToneMapping( vec3 color ) {
  // i conti si fanno su colori come li vede l'occhio
  vec3 c = pow( clamp( NeutralToneMapping( color ), 0.0, 1.0 ), vec3( 1.0 / 2.2 ) );
  // via la patina gialla
  c *= 1.0 + ( 0.35 + 0.65 * luminoso( c ) ) * ( 1.0 - 0.75 * sembraPelle( c ) ) * vec3( -0.03, 0.0, 0.1 );
  c = min( c, 1.0 );
  // più chiari i mezzi toni, poi più contrasto: il nero resta nero e il bianco non si brucia
  c += c * ( 1.0 - c ) * 0.22;
  c += ( c * c * ( 3.0 - 2.0 * c ) - c ) * 0.25 * ( 1.0 - 0.7 * sembraPelle( c ) );
  // più accesi, soprattutto i colori spenti
  float acceso = max( c.r, max( c.g, c.b ) ) - min( c.r, min( c.g, c.b ) );
  float forza = 0.5 * ( 1.0 - 0.55 * acceso ) * ( 1.0 - 0.8 * sembraPelle( c ) );
  c = mix( vec3( luminoso( c ) ), c, 1.0 + forza );
  return pow( clamp( c, 0.0, 1.0 ), vec3( 2.2 ) );
}
`

ShaderChunk.tonemapping_pars_fragment = ShaderChunk.tonemapping_pars_fragment.replace(
  'vec3 CustomToneMapping( vec3 color ) { return color; }',
  VIVIDO,
)

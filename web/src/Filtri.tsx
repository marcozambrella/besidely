// I filtri facoltativi per chi confonde alcuni colori: spostano quelli che si somigliano verso altri che vede bene.
// Matrici: quanto si perde con ogni daltonismo (Machado 2009), rimesso negli altri canali. Li accende index.css.
export function Filtri() {
  return (
    <svg className="filtri" aria-hidden="true">
      <filter id="filtro-protan">
        <feColorMatrix values="1 0 0 0 0  0.478897 0.476911 0.044192 0 0  0.597282 -0.688692 1.09141 0 0  0 0 0 1 0" />
      </filter>
      <filter id="filtro-deutan">
        <feColorMatrix values="1 0 0 0 0  0.16279 0.725047 0.112165 0 0  0.454695 -0.645392 1.190697 0 0  0 0 0 1 0" />
      </filter>
      <filter id="filtro-tritan">
        <feColorMatrix values="0.741159 -0.407208 0.666049 0 0  0.075098 0.585234 0.339668 0 0  0 0 1 0 0  0 0 0 1 0" />
      </filter>
    </svg>
  )
}

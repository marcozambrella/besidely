// Le immagini caricate dalla persona si rimpiccioliscono qui: al server ne arriva una piccola.

/** Ritaglia il centro con le proporzioni chieste e restituisce un JPEG scritto come testo (data:image/jpeg...). */
export async function preparaImmagine(file: File, larghezza: number, altezza: number): Promise<string> {
  const originale = await createImageBitmap(file)
  const scala = Math.max(larghezza / originale.width, altezza / originale.height)
  const largo = originale.width * scala
  const alto = originale.height * scala

  const tela = document.createElement('canvas')
  tela.width = larghezza
  tela.height = altezza
  const pennello = tela.getContext('2d')!
  pennello.fillStyle = '#ffffff' // dietro le parti trasparenti
  pennello.fillRect(0, 0, larghezza, altezza)
  pennello.drawImage(originale, (larghezza - largo) / 2, (altezza - alto) / 2, largo, alto)
  originale.close()
  return tela.toDataURL('image/jpeg', 0.82)
}

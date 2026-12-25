import { createHash } from 'node:crypto'
import { readdirSync, readFileSync } from 'node:fs'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import type { Plugin } from 'vite'

/**
 * L'impronta di ogni modello 3D: cambia solo se cambia il file. I browser tengono i modelli per un giorno, e senza questa
 * chi torna dopo un aggiornamento avrebbe il codice nuovo con i modelli vecchi. La usa modelli.ts.
 */
function versioniModelli(): Record<string, string> {
  const cartella = import.meta.dirname + '/public/modelli/'
  const versioni: Record<string, string> = {}
  for (const file of readdirSync(cartella)) {
    const contenuto = readFileSync(cartella + file)
    const impronta = createHash('sha256').update(contenuto).digest('hex')
    versioni[file.replace('.glb', '')] = impronta.slice(0, 8)
  }
  return versioni
}

/** Sposta il foglio di stile in fondo alla pagina: in testa, finché non arriva, il browser non mostra niente. */
function stileInFondo(): Plugin {
  return {
    name: 'stile-in-fondo',
    transformIndexHtml: {
      order: 'post',
      handler(pagina) {
        const stile = pagina.match(/<link rel="stylesheet"[^>]*>/)
        if (stile === null) {
          return pagina // mentre si sviluppa gli stili li mette il codice
        }
        return pagina.replace(stile[0], '').replace('</body>', stile[0] + '\n  </body>')
      },
    },
  }
}

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), stileInFondo()],
  define: { 'import.meta.env.VERSIONI_MODELLI': JSON.stringify(versioniModelli()) },
})

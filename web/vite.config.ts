import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import type { Plugin } from 'vite'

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
})

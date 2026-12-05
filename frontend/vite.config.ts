import { defineConfig, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'

/** Remove the Google Fonts links (stylesheet and preconnect) from the HTML. */
export const stripExternalFonts = (html: string) =>
  html.replace(/[ \t]*<link\b[^>]*\bfonts\.(?:googleapis|gstatic)\.com[^>]*>[ \t]*\r?\n?/g, '')

/** Offline builds (VITE_STANDALONE set) make no external requests; they use the system Devanagari font. */
function offlineFonts(): Plugin {
  let standalone = false
  return {
    name: 'offline-fonts',
    configResolved(config) { standalone = !!config.env.VITE_STANDALONE },
    transformIndexHtml(html) { return standalone ? stripExternalFonts(html) : html },
  }
}

export default defineConfig({
  plugins: [react(), offlineFonts()],
  server: { proxy: { '/api': { target: 'http://127.0.0.1:8000', ws: true } } },
})

/// <reference types="node" />
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { stripExternalFonts } from './vite.config'

describe('offline build HTML', () => {
  const html = readFileSync(fileURLToPath(new URL('./index.html', import.meta.url)), 'utf8')
  it('removes every external font link and nothing else', () => {
    const out = stripExternalFonts(html)
    expect(html).toContain('fonts.googleapis.com')
    expect(out).not.toMatch(/https?:\/\//)
    expect(out).toContain('<title>')
    expect(out).toContain('src="/src/main.tsx"')
    expect(out).toContain('name="viewport"')
  })
})

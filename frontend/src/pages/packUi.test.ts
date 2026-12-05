import { describe, expect, it } from 'vitest'
import { PackError } from '../data/errors'
import { formatBytes, PACK_ERRORS, packGate } from './packUi'

describe('pack UI helpers', () => {
  it('has a message for every PackError code', () => {
    // the Record type makes a missing code a type error; this guards against empty text
    expect(Object.keys(PACK_ERRORS)).toHaveLength(12)
    for (const m of Object.values(PACK_ERRORS)) {
      expect(m.title).toBeTruthy()
      expect(m.help).toBeTruthy()
    }
    expect(PACK_ERRORS.NO_FOLDER.help).toContain('Documents/SlokaData')
    expect(PACK_ERRORS.NO_FOLDER.help).toContain('USB')
  })
  it('gates data pages by library status', () => {
    expect(packGate({ state: 'closed' })).toBe('wait')
    expect(packGate({ state: 'loading' })).toBe('wait')
    expect(packGate({ state: 'error', error: new PackError('NO_FOLDER', 'x') })).toBe('setup')
    expect(packGate({ state: 'error', error: new PackError('IO', 'x') })).toBe('setup')
    expect(packGate({
      state: 'ready', libraryId: 'FIXTURE', generation: 1, leadMs: 0, notices: [], packCount: 0,
      totalPackBytes: 0, keyCount: 0, badPacks: [],
    })).toBe('page')
  })
  it('formats sizes', () => {
    expect(formatBytes(0)).toBe('0 B')
    expect(formatBytes(1536)).toBe('1.5 KiB')
    expect(formatBytes(100 * 1024 * 1024)).toBe('100.0 MiB')
    expect(formatBytes(3 * 1024 ** 3)).toBe('3.0 GiB')
  })
})

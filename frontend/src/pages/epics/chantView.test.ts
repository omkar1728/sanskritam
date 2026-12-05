import { describe, expect, it } from 'vitest'
import { nextOpen, textHidden, verseAudio } from './chantView'

const ref = { job_id: 1, meter_id: 'm', voice_id: 'v', steps: 1, duration: 1 } // FIXTURE

describe('chant view', () => {
  it('looks verses up by library id', () => {
    const map = { 'ramayana-fixture-001': [ref], 'ramayana-other-sarga': [ref] }
    expect(verseAudio(null, 'ramayana', 'fixture-001')).toBeUndefined()
    expect(verseAudio(map, 'ramayana', 'fixture-001')).toEqual([ref])
    expect(verseAudio(map, 'ramayana', 'fixture-002')).toEqual([])
  })
  it('keeps at most one player open', () => {
    const a = nextOpen(null, 'p1', 'a')
    expect(a).toEqual({ page: 'p1', verse: 'a' })
    expect(nextOpen(a, 'p1', 'b')).toEqual({ page: 'p1', verse: 'b' })
    expect(nextOpen(a, 'p1', 'a')).toBeNull()
    expect(nextOpen(a, 'p2', 'a')).toEqual({ page: 'p2', verse: 'a' })
  })
  it('hides the card text only for an open, ready player', () => {
    expect(textHidden(false, false)).toBe(false)
    expect(textHidden(true, false)).toBe(false)
    expect(textHidden(false, true)).toBe(false)
    expect(textHidden(true, true)).toBe(true)
  })
})

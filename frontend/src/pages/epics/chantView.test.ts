import { describe, expect, it } from 'vitest'
import type { EpicVerse } from '../../types'
import {
  activeVerse, bookmarkLabel, isOcr, isQuarantined, nearSlide, readPath, slideAt, textHidden, verseAudio, withVerse, groupSameText,
} from './chantView'

const ref = { job_id: 1, meter_id: 'm', voice_id: 'v', steps: 1, duration: 1 } // FIXTURE
const all = [{ id: 'a' }, { id: 'b' }, { id: 'c' }] // FIXTURE

describe('chant view', () => {
  it('looks verses up by library id', () => {
    const map = { 'ramayana-fixture-001': [ref], 'ramayana-other-sarga': [ref] }
    expect(verseAudio(null, 'ramayana', 'fixture-001')).toBeUndefined()
    expect(verseAudio(map, 'ramayana', 'fixture-001')).toEqual([ref])
    expect(verseAudio(map, 'ramayana', 'fixture-002')).toEqual([])
  })
  it('keeps a player only on the page it was started on', () => {
    expect(activeVerse(null, 'p1')).toBeNull()
    expect(activeVerse({ page: 'p1', verse: 'a' }, 'p1')).toBe('a')
    expect(activeVerse({ page: 'p1', verse: 'a' }, 'p2')).toBeNull()
  })
  it('hides the card text only for an open, ready player', () => {
    expect(textHidden(false, false)).toBe(false)
    expect(textHidden(true, false)).toBe(false)
    expect(textHidden(false, true)).toBe(false)
    expect(textHidden(true, true)).toBe(true)
  })
  it('adds a requested verse the filter hides, in order', () => {
    expect(withVerse(all, [all[2]], 'a')).toEqual([all[0], all[2]])
    expect(withVerse(all, [all[2]], 'c')).toEqual([all[2]])
    expect(withVerse(all, [all[2]], 'missing')).toEqual([all[2]])
    expect(withVerse(all, [all[2]], null)).toEqual([all[2]])
  })
  it('labels bookmarks', () => {
    const crit = { id: 'x', refs: { critical_smith: { sarga: 2, verse: 5 } } } as EpicVerse
    expect(bookmarkLabel('Fixture', 2, crit, 'Critical 2.5')).toBe('Fixture 2.5')
    expect(bookmarkLabel('Fixture', 2, { id: 'y' } as EpicVerse, 'Vulgate 1.2.3')).toBe('Fixture 2 · Vulgate 1.2.3')
  })
  it('works out slides', () => {
    expect(slideAt(0, 360, 3)).toBe(0)
    expect(slideAt(550, 360, 3)).toBe(2)
    expect(slideAt(9999, 360, 3)).toBe(3)
    expect(slideAt(100, 0, 3)).toBe(0)
    expect([0, 1, 2, 3, 4].filter(i => nearSlide(i, 2))).toEqual([1, 2, 3])
    expect(readPath('/epics/ramayana/1/2', 'a b')).toBe('/epics/ramayana/1/2/read/a%20b')
  })
  it('marks OCR tiers and quarantine', () => {
    const v = { id: 'x', text: { vulgate_sharma: { trust: 'fixture-bad' }, vulgate_gitapress2: { trust: 'ok' } } } as unknown as EpicVerse
    expect(isOcr('sharma') && isOcr('gitapress2') && isOcr('gitapress')).toBe(true)
    expect(isOcr('critical')).toBe(false)
    expect(isQuarantined(v, 'sharma')).toBe(true)
    expect(isQuarantined(v, 'gitapress2')).toBe(false)
    expect(isQuarantined(v, 'gitapress')).toBe(false)
  })
})

describe('groupSameText', () => {
  const item = (text: string, source: string, verse_ref?: string) => ({ text, source, verse_ref })
  it('shows an identical text once and keeps each distinct source', () => {
    const g = groupSameText([item('fixture A', 'x', '1'), item('fixture A ', 'x', '2'), item('fixture A', 'x', '1'), item('fixture B', 'x', '1')])
    expect(g.map(x => x.map(m => `${m.text?.trim()}/${m.verse_ref}`))).toEqual([['fixture A/1', 'fixture A/2'], ['fixture B/1']])
  })
  it('keeps items without text apart', () => {
    expect(groupSameText([item('', 'x'), item('', 'x')])).toHaveLength(2)
  })
})

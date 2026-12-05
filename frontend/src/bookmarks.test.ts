import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { bookmarkPath, bookmarkedSargas, isBookmarked, loadBookmarks, toggleBookmark } from './bookmarks'

// FIXTURE data only: placeholder strings, not real verse text.
const fx = (verseId: string, sarga = 1, epic = 'ramayana') => ({ epic, kanda: 1, sarga, verseId, label: `FIXTURE ${verseId}`, snippet: 'FIXTURE' })
let store: Map<string, string>

beforeEach(() => {
  store = new Map()
  vi.stubGlobal('localStorage', { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => { store.set(k, v) } })
})
afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers() })

describe('bookmarks', () => {
  it('toggles and lists newest first', () => {
    vi.useFakeTimers()
    vi.setSystemTime(1000)
    expect(toggleBookmark(fx('a'))).toBe(true)
    vi.setSystemTime(2000)
    expect(toggleBookmark(fx('b', 2))).toBe(true)
    expect(loadBookmarks().map(b => b.verseId)).toEqual(['b', 'a'])
    expect(loadBookmarks()).toBe(loadBookmarks())
    expect(toggleBookmark(fx('a'))).toBe(false)
    expect(isBookmarked('ramayana', 'a')).toBe(false)
    expect(isBookmarked('ramayana', 'b')).toBe(true)
  })
  it('identifies by epic and verse id', () => {
    toggleBookmark(fx('a'))
    toggleBookmark(fx('a', 3, 'mahabharata'))
    expect(loadBookmarks()).toHaveLength(2)
    expect([...bookmarkedSargas('mahabharata', 1)]).toEqual([3])
    expect([...bookmarkedSargas('mahabharata', 2)]).toEqual([])
  })
  it('tolerates bad or absent storage', () => {
    store.set('sloka.bookmarks', 'not json')
    expect(loadBookmarks()).toEqual([])
    store.set('sloka.bookmarks', '{"a":1}')
    expect(loadBookmarks()).toEqual([])
    store.set('sloka.bookmarks', '[null, 3, {"epic":"x"}]')
    expect(loadBookmarks()).toEqual([])
    vi.stubGlobal('localStorage', undefined)
    expect(loadBookmarks()).toEqual([])
    expect(toggleBookmark(fx('a'))).toBe(false)
  })
  it('builds an encoded path', () => {
    expect(bookmarkPath({ epic: 'ramayana', kanda: 1, sarga: 8, verseId: 'a b&c' })).toBe('/epics/ramayana/1/8?v=a%20b%26c')
  })
})

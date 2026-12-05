import { useSyncExternalStore } from 'react'

export interface Bookmark { epic: string; kanda: number; sarga: number; verseId: string; label: string; snippet: string; savedAt: number }

const KEY = 'sloka.bookmarks'
const listeners = new Set<() => void>()
let cache: { raw: string | null; list: Bookmark[] } = { raw: null, list: [] }

function valid(x: unknown): x is Bookmark {
  const b = x as Partial<Bookmark> | null
  return !!b && typeof b === 'object' && typeof b.epic === 'string' && typeof b.verseId === 'string'
    && typeof b.kanda === 'number' && typeof b.sarga === 'number' && typeof b.label === 'string'
    && typeof b.snippet === 'string' && typeof b.savedAt === 'number'
}

/** Newest first. Returns the same array while storage is unchanged (needed by useSyncExternalStore). */
export function loadBookmarks(): Bookmark[] {
  let raw: string | null = null
  try { raw = localStorage.getItem(KEY) } catch { /* storage unavailable */ }
  if (raw === cache.raw) return cache.list
  let list: Bookmark[] = []
  try {
    const a: unknown = JSON.parse(raw ?? '[]')
    if (Array.isArray(a)) list = a.filter(valid).sort((x, y) => y.savedAt - x.savedAt)
  } catch { /* corrupt value */ }
  cache = { raw, list }
  return list
}

const same = (b: Bookmark, epic: string, verseId: string) => b.epic === epic && b.verseId === verseId

export const isBookmarked = (epic: string, verseId: string): boolean => loadBookmarks().some(b => same(b, epic, verseId))

/** Adds or removes (identity: epic + verseId). Returns the new state; unchanged if storage cannot be written. */
export function toggleBookmark(b: Omit<Bookmark, 'savedAt'>): boolean {
  const list = loadBookmarks()
  const had = list.some(x => same(x, b.epic, b.verseId))
  const next = had ? list.filter(x => !same(x, b.epic, b.verseId)) : [{ ...b, savedAt: Date.now() }, ...list]
  try { localStorage.setItem(KEY, JSON.stringify(next)) } catch { return had }
  listeners.forEach(f => f())
  return !had
}

export const bookmarkedSargas = (epic: string, kanda: number): Set<number> =>
  new Set(loadBookmarks().filter(b => b.epic === epic && b.kanda === kanda).map(b => b.sarga))

function subscribe(f: () => void): () => void {
  listeners.add(f)
  const w = typeof window === 'undefined' ? null : window
  w?.addEventListener('storage', f)
  return () => { listeners.delete(f); w?.removeEventListener('storage', f) }
}

export const useBookmarks = (): Bookmark[] => useSyncExternalStore(subscribe, loadBookmarks, loadBookmarks)

export const bookmarkPath = (b: Pick<Bookmark, 'epic' | 'kanda' | 'sarga' | 'verseId'>): string =>
  `/epics/${b.epic}/${b.kanda}/${b.sarga}?v=${encodeURIComponent(b.verseId)}`

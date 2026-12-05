import type { AudioRef, ChantMap, EpicMeaningItem, EpicVerse } from '../../types'
import { isUnverified, unitLabel } from './helpers'

/** Audio of one epic verse. undefined: the chant map is not loaded, so say nothing about audio. */
export function verseAudio(chants: ChantMap | null, epic: string, verseId: string): AudioRef[] | undefined {
  if (!chants) return undefined
  const key = `${epic}-${verseId}`
  return Object.prototype.hasOwnProperty.call(chants, key) ? chants[key] : []
}

/** The one verse with a mounted player. It is remembered with its page, so another chapter starts without one. */
export const activeVerse = (current: { page: string; verse: string } | null, page: string): string | null =>
  current?.page === page ? current.verse : null

/** The verse card hides its own text only while its player is ready and shows the text itself. */
export const textHidden = (open: boolean, ready: boolean) => open && ready

/** The filtered verses plus the requested one (if the filter hides it), in chapter order. */
export function withVerse<T extends { id: string }>(all: T[], filtered: T[], id: string | null | undefined): T[] {
  if (!id || filtered.some(v => v.id === id) || !all.some(v => v.id === id)) return filtered
  const keep = new Set(filtered.map(v => v.id)).add(id)
  return all.filter(v => keep.has(v.id))
}

/** Bookmark label: '<kanda> <chapter>.<verse>' by critical numbering, else with the full reference. */
export function bookmarkLabel(kanda: string, chapter: number, v: EpicVerse, ref: string): string {
  const n = v.refs?.critical_smith?.verse
  return n != null ? `${kanda} ${chapter}.${n}` : `${kanda} ${chapter} · ${ref}`
}

export const readPath = (sargaUrl: string, verseId: string) => `${sargaUrl}/read/${encodeURIComponent(verseId)}`

/** Slide nearest to a scroll position; slides 0..count-1 are verses, slide `count` is the end slide. */
export function slideAt(scrollLeft: number, width: number, count: number): number {
  if (width <= 0) return 0
  return Math.min(count, Math.max(0, Math.round(scrollLeft / width)))
}

/** Only the current slide and its neighbours have content. */
export const nearSlide = (i: number, current: number) => Math.abs(i - current) <= 1

export const isOcr = (key: string) => key === 'gitapress' || key === 'gitapress2' || key === 'sharma'

/** The trust-gated OCR tiers are quarantined unless their trust is 'ok'. */
export function isQuarantined(v: EpicVerse, key: string): boolean {
  if (key !== 'sharma' && key !== 'gitapress2') return false
  const text = v.text as unknown as Record<string, { trust?: string } | null | undefined> | null | undefined
  const tier = text?.[`vulgate_${key}`]
  return !!tier && tier.trust !== 'ok'
}

/** Items with identical text form one group (display only), keeping one item for each distinct source line. */
export function groupSameText(items: EpicMeaningItem[]): EpicMeaningItem[][] {
  const groups = new Map<unknown, Map<string, EpicMeaningItem>>()
  for (const m of items) {
    const key = m.text?.trim() || m
    const source = JSON.stringify([unitLabel(m), isUnverified(m), !!m.spans_beyond_this_verse, m.provenance, m.rights, m.licence_note, m.ref, m.note])
    const g = groups.get(key) ?? new Map<string, EpicMeaningItem>()
    groups.set(key, g.set(source, m))
  }
  return [...groups.values()].map(g => [...g.values()])
}

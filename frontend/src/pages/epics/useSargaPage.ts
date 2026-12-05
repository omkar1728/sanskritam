import { useEffect, useMemo, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api } from '../../api'
import { useBookmarks } from '../../bookmarks'
import {
  activeSources, chapterNo, epicLabels, filterBySources, loadSourceSel, loadVariantPref, parseNum, saveSourceSel,
  saveVariantPref, sourceCounts,
} from './helpers'
import type { VariantKey } from './helpers'
import { useEpic, useLoad } from './useLoad'

/** Everything the sarga page and the full-page reader share: params, verses, chants, preferences, bookmarks. */
export function useSargaPage() {
  const p = useParams()
  const id = p.epic ?? 'ramayana'
  const lb = epicLabels(useEpic(id), id)
  const k = parseNum(p.kanda), s = parseNum(p.sarga)
  const { data, error, loading } = useLoad(
    () => (k == null || s == null ? Promise.reject(new Error(`Invalid ${lb.book} or ${lb.chapter}`)) : api.epicSarga(id, k, s)), [id, k, s])
  // chants of this chapter's verses, keyed by library verse id; while loading or on failure the text stays as is
  const chants = useLoad(
    () => (k == null || s == null ? Promise.resolve({}) : api.chants(id, k, s)), [id, k, s])
  const [pref, setPref] = useState<string | null>(() => loadVariantPref())
  const choosePref = (key: VariantKey) => { setPref(key); saveVariantPref(key) }
  // the selection is remembered per epic, so it is reloaded when the epic changes
  const [src, setSrc] = useState(() => ({ id, sel: loadSourceSel(id) }))
  const sel = src.id === id ? src.sel : loadSourceSel(id)
  const chooseSrc = (x: typeof sel) => { setSrc({ id, sel: x }); saveSourceSel(id, x) }
  const counts = useMemo(() => sourceCounts(data?.verses ?? []), [data])
  // Only ticked options that exist in this chapter apply, so a stale remembered tick cannot hide everything.
  const active = activeSources(id, sel, counts)
  const filtered = data ? filterBySources(data.verses, active) : []
  const kName = data?.kanda.name_en ?? `${lb.book} ${k}`
  const disp = data?.verses.find(v => v.adhyaya_display != null)?.adhyaya_display
  const chapter = chapterNo(data?.sarga ?? s ?? 0, disp)
  const bookmarks = useBookmarks()
  const marked = new Set(bookmarks.filter(b => b.epic === id).map(b => b.verseId))
  return { id, lb, k, s, data, error, loading, chants, pref, choosePref, counts, active, chooseSrc, filtered, kName, disp, chapter, marked }
}
export type SargaPage = ReturnType<typeof useSargaPage>

/** Keeps the `.ep-target` card just below the sticky variant bar, from the first render on and through later layout
 *  changes (audio rows, off-screen cards getting their real height), until the user does anything. `key` is null
 *  until there is something to jump to. */
export function useScrollToTarget(key: string | null) {
  useEffect(() => {
    if (!key) return
    let at = { y: -1, height: -1 }
    const scroll = () => {
      const card = document.querySelector<HTMLElement>('.ep-target')
      if (!card) return
      // the bar wraps to a different number of rows depending on the width, so it is measured
      const bar = document.querySelector<HTMLElement>('.ep-toggle')
      card.style.scrollMarginTop = `${(bar?.offsetHeight ?? 0) + 8}px`
      card.scrollIntoView({ block: 'start' })
      at = { y: window.scrollY, height: document.documentElement.scrollHeight }
    }
    scroll()
    const timers = [100, 350, 800].map(ms => window.setTimeout(scroll, ms))
    const resized = new ResizeObserver(scroll)
    resized.observe(document.body)
    const events = ['touchstart', 'wheel', 'mousedown', 'keydown'] as const
    // a scroll with unchanged page height that we did not make is the user's (e.g. dragging the scrollbar)
    const onScroll = () => {
      if (document.documentElement.scrollHeight === at.height && Math.abs(window.scrollY - at.y) > 2) stop()
    }
    function stop() {
      timers.forEach(clearTimeout)
      resized.disconnect()
      window.removeEventListener('scroll', onScroll)
      events.forEach(e => window.removeEventListener(e, stop))
    }
    window.addEventListener('scroll', onScroll, { passive: true })
    events.forEach(e => window.addEventListener(e, stop, { passive: true }))
    return stop
  }, [key])
}

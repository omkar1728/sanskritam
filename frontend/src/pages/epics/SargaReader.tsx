import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { nearSlide, readPath, slideAt, withVerse } from './chantView'
import { chapterTitle, kandaPath, sargaPath } from './helpers'
import { Status } from './Shared'
import { useSargaPage } from './useSargaPage'
import VerseCard from './VerseCard'

/** Full page, one verse per slide, within one chapter. */
export default function SargaReader() {
  const p = useParams()
  return <Reader key={`${p.epic}/${p.kanda}/${p.sarga}`} verseId={p.verseId ?? ''} />
}

function Reader({ verseId }: { verseId: string }) {
  const view = useSargaPage()
  const { id, lb, k, s, data, error, loading, chants, active, filtered, kName, disp } = view
  const navigate = useNavigate()
  // the verse the reader was opened on: it stays in the slides even if the source filter would hide it
  const [entry] = useState(verseId)
  const verses = data ? withVerse(data.verses, filtered, entry) : []
  const n = verses.length
  const start = Math.max(0, verses.findIndex(v => v.id === entry))
  const [moved, setMoved] = useState<number | null>(null)
  const index = moved ?? start
  const track = useRef<HTMLDivElement>(null)
  const indexRef = useRef(index)
  useEffect(() => { indexRef.current = index }, [index])
  // the one mounted player; it is dropped as soon as its slide is left
  const [playing, setPlaying] = useState<string | null>(null)
  const current = verses[index]?.id

  const loaded = n > 0
  useLayoutEffect(() => {
    const el = track.current
    if (!loaded || !el) return
    const align = () => { el.scrollLeft = indexRef.current * el.clientWidth }
    align()
    window.addEventListener('resize', align)
    return () => window.removeEventListener('resize', align)
  }, [loaded])
  // the first position, before any move
  useLayoutEffect(() => {
    const el = track.current
    if (loaded && el && moved == null) el.scrollLeft = start * el.clientWidth
  }, [loaded, start, moved])

  const sargaUrl = k != null && s != null ? sargaPath(k, s, id) : '/epics'
  // keep the URL on the shown verse, replacing, so that Back leaves the reader in one step
  useEffect(() => {
    if (current && current !== verseId) navigate(readPath(sargaUrl, current), { replace: true })
  }, [current, verseId, sargaUrl, navigate])

  const show = (i: number) => {
    if (i === index) return
    setPlaying(null)
    setMoved(i)
  }
  const go = (i: number) => {
    const el = track.current
    if (!el || i < 0 || i > n) return
    el.scrollLeft = i * el.clientWidth
    show(i)
  }

  const title = data ? chapterTitle(lb.chapter, data.sarga, disp, data.layer, true) : `${lb.chapter} ${s ?? '?'}`
  return (
    <div className="ep-reader">
      <div className="ep-reader-bar top">
        <Link to={current ? `${sargaUrl}?v=${encodeURIComponent(current)}` : sargaUrl}>← List</Link>
        <strong>{kName} · {title}</strong>
        {active.length > 0 && <span className="ep-badge">source filter on</span>}
      </div>
      {!loaded && (
        <div className="ep-slide">
          <Status loading={loading} error={error} empty={!!data} />
        </div>
      )}
      {chants.error && <p className="danger" role="alert">Could not load the audio list: {chants.error}</p>}
      {loaded && k != null && (
        <>
          <div className="ep-track" ref={track}
            onScroll={e => show(slideAt(e.currentTarget.scrollLeft, e.currentTarget.clientWidth, n))}>
            {verses.map((v, i) => (
              <div className="ep-slide" key={v.id}>
                {nearSlide(i, index) && (
                  <VerseCard page={view} v={v} slide playing={i === index && playing === v.id}
                    onPlay={setPlaying} />
                )}
              </div>
            ))}
            <div className="ep-slide ep-end">
              {nearSlide(n, index) && (
                <div className="card">
                  <p>End of {title}. Open a new {lb.chapter.toLowerCase()} to continue.</p>
                  <Link className="btn" to={kandaPath(k, id)}>{lb.chapter} list</Link>
                </div>
              )}
            </div>
          </div>
          <div className="ep-reader-bar bottom">
            <button type="button" className="btn secondary" disabled={index <= 0} onClick={() => go(index - 1)}>← Previous</button>
            <span role="status">{index < n ? `${index + 1} of ${n}` : 'End'}</span>
            <button type="button" className="btn secondary" disabled={index >= n} onClick={() => go(index + 1)}>Next →</button>
          </div>
        </>
      )}
    </div>
  )
}

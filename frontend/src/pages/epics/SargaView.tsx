import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import type { SargaDetail } from '../../types'
import { activeVerse, withVerse } from './chantView'
import {
  VARIANTS, availableVariants, chapterTitle, epicPath, isVariantKey, kandaPath, layerBadge, sargaPath, sourceOptions,
} from './helpers'
import SourceFilter from './SourceFilter'
import { Crumbs, Status } from './Shared'
import { useScrollToTarget, useSargaPage } from './useSargaPage'
import VerseCard from './VerseCard'
import { Items, Lazy, Loose, count } from './verseParts'

function Pager({ d, k, epic, chapter }: { d: SargaDetail; k: number; epic: string; chapter: string }) {
  return (
    <div className="ep-pager">
      {d.prev ? <Link to={sargaPath(k, d.prev.sarga, epic)}>← {chapterTitle(chapter, d.prev.sarga, d.prev.adhyaya_display, null, true)}</Link> : <span />}
      {d.next ? <Link to={sargaPath(k, d.next.sarga, epic)}>{chapterTitle(chapter, d.next.sarga, d.next.adhyaya_display, null, true)} →</Link> : <span />}
    </div>
  )
}

export default function SargaView() {
  const view = useSargaPage()
  const { id, lb, k, s, data, error, loading, chants, pref, choosePref, counts, active, chooseSrc, filtered, kName, disp } = view
  const [query] = useSearchParams()
  const target = query.get('v')
  // the one mounted player, remembered with its chapter so that another chapter starts without one
  const page = `${id}/${k}/${s}`
  const [playingAt, setPlayingAt] = useState<{ page: string; verse: string } | null>(null)
  const playing = activeVerse(playingAt, page)
  const play = (verse: string) => setPlayingAt({ page, verse })
  const meta = data?.meta
  const titleHi = meta?.title_hi_from_in, titleEn = meta?.title_en_from_in, intro = meta?.intro_en_from_net
  const heading = data ? chapterTitle(lb.chapter, data.sarga, disp, data.layer) : `${lb.chapter} ${s ?? '?'}`
  const badge = data ? layerBadge(data.layer, data.sarga) : null
  const licence = meta?.licence_note ?? data?.verses.find(v => v.licence_note)?.licence_note
  const chMeanings = meta?.meanings?.english_translation
  const sc = meta?.southern_chapters?.filter(c => c.head || c.topic)
  const unplacedT = meta?.translations_unplaced_verse ?? [], unplacedS = meta?.supplements_unplaced_verse ?? []
  const present = data ? VARIANTS.filter(x => data.verses.some(v => availableVariants(v).includes(x.key))) : VARIANTS
  // the verse asked for by the URL stays visible even if the source filter would hide it
  const shownVerses = data ? withVerse(data.verses, filtered, target) : []
  const showBar = !!data && data.verses.length > 0 && Object.values(counts).some(n => Number(n) > 0)

  // jump to the requested verse as soon as the sarga is rendered, without waiting for the audio list
  useScrollToTarget(target && data ? `${page}/${target}` : null)
  return (
    <>
      <Crumbs items={[
        { label: 'Epics', to: '/epics' }, { label: lb.name, to: epicPath(id) },
        { label: kName, to: k != null ? kandaPath(k, id) : undefined }, { label: data ? chapterTitle(lb.chapter, data.sarga, disp, data.layer, true) : heading },
      ]} />
      <Status loading={loading} error={error} empty={!!data && data.verses.length === 0} />
      {data && k != null && (
        <>
          <h1>{kName} · {heading}{badge && data.sarga !== 0 ? <span className="ep-badge warn" style={{ marginLeft: '.6rem' }}>{badge}</span> : null}</h1>
          {titleHi && <div className="devanagari" style={{ fontSize: '1.2rem' }}>{titleHi}</div>}
          {titleEn && <h2>{titleEn}</h2>}
          {(titleHi || titleEn) && <p className="muted">Titles from valmikiramayan.in (unreviewed).</p>}
          {intro && <details><summary>Introduction (English, from valmikiramayan.net)</summary><p className="ep-intro">{intro}</p></details>}
          {licence && <p className="ep-notice" role="note">{licence}</p>}
          {meta?.review_status && <p className="muted">Chapter review status: <span className="ep-badge warn">{meta.review_status}</span></p>}
          {sc && sc.length > 0 && (
            <Lazy summary="Southern chapter heading and topic">{() => sc.map((c, i) => (
              <div className="ep-item" key={i}>
                {c.head && <strong className="devanagari" style={{ fontSize: '1.1rem' }}>{c.head}</strong>}
                {c.topic && <div className="devanagari" style={{ fontSize: '1rem' }}>{c.topic}</div>}
              </div>
            ))}</Lazy>
          )}
          {chMeanings && chMeanings.length > 0 && (
            <Lazy summary={`Chapter-level English: ${[...new Set(chMeanings.map(c => c.source).filter(Boolean))].join('; ') || 'source unknown'} (long)${count(chMeanings)}`}>{() => (
              <Items items={chMeanings} review={meta?.review_status ?? 'unreviewed'} kind="text" />
            )}</Lazy>
          )}
          {(unplacedT.length > 0 || unplacedS.length > 0) && (
            <Lazy summary={`Unplaced translations (${unplacedT.length}) and supplements (${unplacedS.length})`}>{() => (
              <>
                {unplacedT.length > 0 && <><h4>Unplaced translations (unverified)</h4><Loose items={unplacedT} /></>}
                {unplacedS.length > 0 && <><h4>Unplaced supplements</h4><Loose items={unplacedS} /></>}
              </>
            )}</Lazy>
          )}
          <Pager d={data} k={k} epic={id} chapter={lb.chapter} />
          {data.verses.length > 0 && (
            <div className="ep-toggle" role="group" aria-label="Text variant">
              {present.map(x => (
                <button key={x.key} className={pref === x.key || (!isVariantKey(pref) && x.key === 'critical') ? 'on' : ''} onClick={() => choosePref(x.key)}>{x.label}</button>
              ))}
            </div>
          )}
          {showBar && <SourceFilter options={sourceOptions(id)} counts={counts} selected={active} shown={shownVerses.length} total={data.verses.length} onChange={chooseSrc} />}
          {data.verses.length > 0 && shownVerses.length === 0 && <p className="muted" role="status">No verses in this chapter match the selected sources. Use Clear to show all.</p>}
          {chants.error && <p className="danger" role="alert">Could not load the audio list: {chants.error}</p>}
          {shownVerses.map(v => <VerseCard key={v.id} page={view} v={v} playing={playing === v.id} onPlay={play}
            target={v.id === target} />)}
          <Pager d={data} k={k} epic={id} chapter={lb.chapter} />
        </>
      )}
    </>
  )
}

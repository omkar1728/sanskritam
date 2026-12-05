import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { toggleBookmark } from '../../bookmarks'
import type { AudioRef, EpicVerse } from '../../types'
import { bookmarkLabel, isOcr, isQuarantined, readPath, textHidden, verseAudio } from './chantView'
import {
  VARIANTS, pickVariant, refLabel, sargaPath, variantForSources, variantLines, variantSource, verseKindBadge,
} from './helpers'
import InlineChant from './InlineChant'
import type { SargaPage } from './useSargaPage'
import { Alignment, Items, Lazy, Notes, Supplements, Variants, count } from './verseParts'

const fmtDur = (s: number) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}`
const olderBadge = (a: AudioRef) => a.legacy ? <span className="ep-badge warn">older audio</span> : null

/** Translations and word-by-word, always shown. Empty ones are omitted. */
function Meanings({ v, review }: { v: EpicVerse; review: string }) {
  const m = v.meanings ?? {}
  const english = m.english_translation ?? []
  const hindi = [...(m.hindi_translation ?? []), ...(m.hindi_translation_gitapress ?? []), ...(m.hindi_translation_sharma ?? [])]
  const words = m.english_word_by_word ?? [], hindiWords = m.hindi_word_by_word ?? []
  if (!english.length && !hindi.length && !words.length && !hindiWords.length) {
    return <p className="muted">Translations and word-by-word: none available.</p>
  }
  return (
    <div className="ep-meanings">
      {english.length > 0 && <section><h4>English translation</h4><Items items={english} review={review} kind="text" /></section>}
      {hindi.length > 0 && <section><h4>Hindi translation</h4><Items items={hindi} review={review} kind="text" merge /></section>}
      {(words.length > 0 || hindiWords.length > 0) && (
        <section>
          <h4>Word by word</h4>
          {words.length > 0 && <Items items={words} review={review} kind="words" />}
          {hindiWords.length > 0 && <><h5>Hindi word table (unverified, looks machine-generated)</h5><Items items={hindiWords} review={review} kind="words" /></>}
        </section>
      )}
    </div>
  )
}

interface Props {
  page: SargaPage
  v: EpicVerse
  /** This verse has the one mounted player. */
  playing: boolean
  onPlay: (verseId: string) => void
  /** The card was requested by the URL. */
  target?: boolean
  /** The card is a slide of the full-page reader. */
  slide?: boolean
}

export default function VerseCard({ page, v, playing, onPlay, target, slide }: Props) {
  const { id: epic, k, s, pref, active } = page
  const [ready, setReady] = useState(false)
  const audioBox = useRef<HTMLDivElement>(null)
  // starting this player removes another one, which may sit above and move this card out of view
  useEffect(() => { if (playing && !slide) audioBox.current?.scrollIntoView({ block: 'nearest' }) }, [playing, slide])
  const audio = verseAudio(page.chants.data, epic, v.id)
  const first = audio?.[0]
  const forced = active.length ? variantForSources(v, active) : null
  const key = pickVariant(v, forced ?? pref)
  const lines = key ? variantLines(v, key) : null
  const southern = variantLines(v, 'southern')
  const iast = variantLines(v, 'iast')
  const m = v.meanings ?? {}
  const review = v.review_status ?? 'unreviewed'
  const known = ['translation_unit_refs', 'english_translation', 'english_word_by_word', 'english_commentary', 'hindi_translation', 'hindi_word_by_word', 'hindi_translation_gitapress', 'hindi_translation_sharma']
  const other = Object.entries(m).filter(([name, x]) => !known.includes(name) && x && x.length)
  const marked = page.marked.has(v.id)
  const bookmark = () => {
    if (k == null || s == null) return
    toggleBookmark({
      epic, kanda: k, sarga: s, verseId: v.id,
      label: bookmarkLabel(page.kName, page.chapter, v, refLabel(v)), snippet: lines?.[0] ?? '',
    })
  }
  return (
    <article className={'card ep-verse' + (target ? ' ep-target' : '')} id={`v-${v.seq_in_sarga ?? v.id}`}
      aria-current={target ? 'true' : undefined}>
      <div className="ep-ref">
        <strong>{refLabel(v)}</strong>
        {verseKindBadge(v.kind) && <span className="ep-badge">{verseKindBadge(v.kind)}</span>}
        <span className="ep-badge warn">{review}</span>
        {key && <span className="ep-badge">{VARIANTS.find(x => x.key === key)?.label}{key === 'critical' ? ' · derived punctuation' : ''}{isOcr(key) ? ' · OCR, unverified' : ''}</span>}
        {key && isQuarantined(v, key) && <span className="ep-badge warn">quarantined</span>}
      </div>
      <div className="ep-actions">
        <button type="button" className="btn secondary" aria-pressed={marked} onClick={bookmark}>
          {marked ? '★ Bookmarked' : '☆ Bookmark'}
        </button>
        {!slide && k != null && s != null && <Link to={readPath(sargaPath(k, s, epic), v.id)}>Open full page</Link>}
      </div>
      <div className="ep-text" hidden={textHidden(playing && !!first, ready)}>
        {lines ? <div className={key === 'iast' || key === 'raw' ? 'ep-pre' : 'devanagari'} lang="sa">{lines.join('\n')}</div> : <p className="muted">No text available.</p>}
        {key === 'hv_deva' && <div className="ep-src"><span className="ep-badge warn">machine transliteration</span><span>{variantSource(v, 'hv_deva')}</span></div>}
        {key === 'passage' && v.passage && (
          <div className="ep-src">
            {v.passage.passage_id && <span>{v.passage.passage_id}</span>}
            {v.passage.kind && <span className="ep-badge">{v.passage.kind.replace(/_/g, ' ')}</span>}
            {v.passage.placement && <span>{v.passage.placement.replace(/_/g, ' ')}</span>}
            {v.passage.apparatus?.map((a, i) => <span key={i}>{a}</span>)}
          </div>
        )}
      </div>
      {audio && (
        <div className="ep-audio" ref={audioBox}>
          {first ? (
            <>
              <div className="ep-src">
                <span>Audio: {first.meter_id} · {first.voice_id} · {first.steps} steps · {fmtDur(first.duration)}</span>
                {olderBadge(first)}
              </div>
              {playing
                ? <InlineChant key={first.job_id} verseId={`${epic}-${v.id}`} audio={first} onReady={setReady} autoPlay />
                : <button type="button" className="btn ep-play" onClick={() => onPlay(v.id)}>▶ Play</button>}
              {audio.slice(1).map(a => (
                <div className="ep-src" key={a.job_id}>
                  <Link to={`/learn/${a.job_id}`}>▶ {a.meter_id} · {a.voice_id} · {a.steps} steps · {fmtDur(a.duration)}</Link>
                  {olderBadge(a)}
                </div>
              ))}
            </>
          ) : <span className="muted">No audio yet</span>}
        </div>
      )}
      {iast && key !== 'iast' && (
        <div className="ep-item">
          <div className="ep-src"><span className="ep-badge">IAST original</span><span>{variantSource(v, 'iast')}</span></div>
          <div className="ep-pre" lang="sa">{iast.join('\n')}</div>
        </div>
      )}
      {southern && key !== 'southern' && (
        <div className="ep-item">
          <div className="ep-src"><span className="ep-badge">Southern recension</span><span>{variantSource(v, 'southern') ?? 'SARIT'}</span></div>
          <div className="devanagari" lang="sa" style={{ fontSize: '1.15rem', whiteSpace: 'pre-wrap' }}>{southern.join('\n')}</div>
        </div>
      )}
      <Meanings v={v} review={review} />
      <Lazy summary={`Commentary${count(m.english_commentary)}`}>{() => <Items items={m.english_commentary} review={review} kind="text" />}</Lazy>
      {other.map(([name, items]) => <Lazy key={name} summary={name.replace(/_/g, ' ')}>{() => <Items items={items} review={review} kind="text" />}</Lazy>)}
      <Lazy summary={`Supplements${count(v.supplements)}`}>{() => v.supplements?.length ? <Supplements items={v.supplements} /> : <p className="muted">None.</p>}</Lazy>
      <Lazy summary="All text variants">{() => <Variants v={v} />}</Lazy>
      <Lazy summary={`Alignment${count(v.alignment)}`}>{() => v.alignment?.length ? <Alignment rows={v.alignment} /> : <p className="muted">None.</p>}</Lazy>
      <Lazy summary={`Critical edition notes${count(v.critical_edition_notes)}`}>{() => v.critical_edition_notes?.length ? <Notes notes={v.critical_edition_notes} /> : <p className="muted">None.</p>}</Lazy>
      <Lazy summary={`Flags${count(v.flags)}`}>{() => v.flags?.length ? <ul>{v.flags.map(f => <li key={f}>{f}</li>)}</ul> : <p className="muted">None.</p>}</Lazy>
    </article>
  )
}

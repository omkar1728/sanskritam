import { Fragment, useState } from 'react'
import type { ReactNode } from 'react'
import type { CriticalNote, EpicAlignmentRow, EpicMeaningItem, EpicSupplement, EpicVerse } from '../../types'
import { groupSameText, isOcr, isQuarantined } from './chantView'
import { VARIANTS, isUnverified, looseText, unitLabel, variantLines, variantSource } from './helpers'

/** Renders children only once the <details> has been opened (keeps long sargas fast). */
export function Lazy({ summary, children }: { summary: string; children: () => ReactNode }) {
  const [open, setOpen] = useState(false)
  return (
    <details onToggle={e => { if ((e.currentTarget as HTMLDetailsElement).open) setOpen(true) }}>
      <summary>{summary}</summary>
      {open && children()}
    </details>
  )
}

function Src({ m, review }: { m: EpicMeaningItem; review: string }) {
  return (
    <div className="ep-src">
      <span>Source: {unitLabel(m)}</span>
      <span className="ep-badge warn">{review}</span>
      {isUnverified(m) && <span className="ep-badge warn">unverified</span>}
      {m.spans_beyond_this_verse && <span className="ep-badge">spans beyond this verse</span>}
      {m.provenance && <span>{m.provenance}</span>}
      {m.rights && <span>Rights: {m.rights}</span>}
      {m.licence_note && <span>Licence: {m.licence_note}</span>}
      {m.ref && <span>Ref: {m.ref}</span>}
    </div>
  )
}

/** `merge`: show identical texts once, with each of their sources below. */
export function Items({ items, review, kind, merge }: { items: EpicMeaningItem[] | null | undefined; review: string; kind: 'text' | 'words'; merge?: boolean }) {
  if (!items || !items.length) return <p className="muted">None available.</p>
  return (
    <>
      {(merge ? groupSameText(items) : items.map(m => [m])).map((group, i) => { const m = group[0]; return (
        <div className="ep-item" key={i}>
          {kind === 'text' && <p className="ep-pre" lang="en">{m.text}</p>}
          {kind === 'words' && m.words && (
            <div className="ep-table-wrap">
              <table className="ep-table">
                <thead>
                  <tr>
                    {m.words.some(w => w.roman_itrans) ? (
                      <><th>ITRANS</th><th>Devanagari (machine-converted)</th><th>English</th></>
                    ) : (
                      <><th>Sanskrit</th><th>Hindi</th></>
                    )}
                  </tr>
                </thead>
                <tbody>
                  {m.words.map((w, j) => w.roman_itrans !== undefined || w.devanagari_machine_converted !== undefined ? (
                    <tr key={j}><td>{w.roman_itrans}</td><td className="devanagari" style={{ fontSize: '1.1rem' }}>{w.devanagari_machine_converted}</td><td>{w.english}</td></tr>
                  ) : (
                    <tr key={j}><td className="devanagari" style={{ fontSize: '1.1rem' }}>{w.sanskrit}</td><td>{w.hindi}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {group.map((x, j) => (
            <Fragment key={j}>
              <Src m={x} review={review} />
              {x.note && <div className="ep-src">{x.note}</div>}
            </Fragment>
          ))}
        </div>
      ) })}
    </>
  )
}

export const count = (a: unknown[] | null | undefined) => (a && a.length ? ` (${a.length})` : '')

export function Alignment({ rows }: { rows: EpicAlignmentRow[] }) {
  return (
    <>
      {rows.map((r, i) => (
        <div className="ep-item" key={i}>
          <div className="ep-src">
            <span>Row {i + 1}</span>
            {r.confidence && <span className={`ep-badge${r.confidence === 'high' ? '' : ' warn'}`}>confidence: {r.confidence}</span>}
            {r.similarity && Object.entries(r.similarity).map(([k, v]) => <span key={k}>{k}: {Number(v).toFixed(2)}</span>)}
          </div>
          {([['smith', 'Critical'], ['net', 'net'], ['in', '.in'], ['gp', 'Gita Press']] as const).map(([k, l]) =>
            r[k] ? <div key={k}><span className="muted">{l}: </span><span className="devanagari" style={{ fontSize: '1.1rem' }}>{r[k]}</span></div> : null)}
          {r.word_diffs && Object.entries(r.word_diffs).map(([k, d]) => (
            <div key={k} className="ep-src">
              <span>{k}:</span>
              {d.map((x, j) => <span key={j} className="devanagari" style={{ fontSize: '1rem' }}>{x.a || '∅'} → {x.b || '∅'}</span>)}
            </div>
          ))}
        </div>
      ))}
    </>
  )
}

export function Variants({ v }: { v: EpicVerse }) {
  return (
    <>
      {VARIANTS.map(({ key, label }) => {
        const lines = variantLines(v, key)
        return (
          <div className="ep-item" key={key}>
            <strong>{label}</strong>{key === 'critical' && <span className="muted"> (derived punctuation)</span>}
            {lines ? <div className="devanagari" style={{ fontSize: '1.15rem', whiteSpace: 'pre-wrap' }}>{lines.join('\n')}</div> : <p className="muted">Not available.</p>}
            {lines && (
              <div className="ep-src">
                <span>Source: {variantSource(v, key) ?? 'unknown'}{isOcr(key) && ' (OCR, unverified)'}</span>
                {isQuarantined(v, key) && <span className="ep-badge warn">quarantined</span>}
              </div>
            )}
          </div>
        )
      })}
    </>
  )
}

export function Supplements({ items }: { items: (EpicSupplement | string)[] }) {
  return (
    <>
      {items.map((x, i) => typeof x === 'string' ? <p key={i} className="ep-pre">{x}</p> : (
        <div className="ep-item" key={i}>
          <div className="ep-src">
            {x.passage_id && <span>{x.passage_id}</span>}
            {x.kind && <span className="ep-badge">{x.kind.replace(/_/g, ' ')}</span>}
            {x.placement && <span>{x.placement.replace(/_/g, ' ')}</span>}
          </div>
          {x.apparatus?.length ? <div className="ep-src">{x.apparatus.join(' ')}</div> : null}
          <div className="devanagari" style={{ fontSize: '1.1rem', whiteSpace: 'pre-wrap' }}>
            {(x.lines ?? []).map(l => (typeof l === 'string' ? l : l.text ?? '')).join('\n')}
          </div>
        </div>
      ))}
    </>
  )
}

export function Loose({ items }: { items: unknown[] }) {
  return <>{items.map((x, i) => <p key={i} className="ep-pre ep-item">{looseText(x)}</p>)}</>
}

export function Notes({ notes }: { notes: (CriticalNote | string)[] }) {
  return (
    <>
      {notes.map((n, i) => typeof n === 'string' ? <p key={i} className="ep-pre">{n}</p> : (
        <div className="ep-item" key={i}>
          {n.comment && <p className="ep-pre">{n.comment}</p>}
          {n.star_passages?.map((s, j) => (
            <div key={j}><strong>{s.label}</strong><div className="devanagari" style={{ fontSize: '1.1rem', whiteSpace: 'pre-wrap' }}>{s.lines?.join('\n')}</div></div>
          ))}
        </div>
      ))}
    </>
  )
}

import type { SourceKey } from './helpers'
import '../home.css'

interface Props {
  options: { key: SourceKey; label: string }[]
  counts: Record<SourceKey, number>
  selected: SourceKey[]
  shown: number
  total: number
  onChange: (s: SourceKey[]) => void
}

export default function SourceFilter({ options, counts, selected, shown, total, onChange }: Props) {
  const toggle = (k: SourceKey) => onChange(selected.includes(k) ? selected.filter(x => x !== k) : [...selected, k])
  return (
    <details className="ep-filter">
      <summary>Sources: {selected.length ? `${selected.length} selected` : 'all'} · {shown} of {total} verses</summary>
      <fieldset>
        <legend>Show verses that have any of these sources</legend>
        {options.map(({ key, label }) => {
          const n = counts[key]
          return (
            <label key={key} className={n === 0 ? 'off' : undefined}>
              <input type="checkbox" checked={selected.includes(key)} disabled={n === 0} onChange={() => toggle(key)} />
              {label} {n}
            </label>
          )
        })}
      </fieldset>
      <div className="ep-filter-bar" role="status">
        <span>Showing {shown} of {total} verses</span>
        <button type="button" onClick={() => onChange([])} disabled={!selected.length}>Clear</button>
      </div>
    </details>
  )
}

import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, FALLBACK_EXECUTORS } from '../api'
import type { ExecutorInfo, Job, Meter, MeterSuggestion, Verse, Voice } from '../types'

const FINAL = ['done', 'failed', 'cancelled']

export default function Generate() {
  const [mode, setMode] = useState<'verse' | 'epic'>('verse')
  const [params] = useSearchParams()
  const [verses, setVerses] = useState<Verse[]>([])
  const [meters, setMeters] = useState<Meter[]>([])
  const [voices, setVoices] = useState<Voice[]>([])
  const [verseId, setVerseId] = useState(params.get('verse') ?? '')
  const [meterId, setMeterId] = useState('')
  const [voiceId, setVoiceId] = useState('')
  const [executor, setExecutor] = useState('')
  const [device, setDevice] = useState('')
  const [steps, setSteps] = useState('16')
  const [seed, setSeed] = useState('')
  const [sugg, setSugg] = useState<MeterSuggestion[]>([])
  const [err, setErr] = useState('')
  const [job, setJob] = useState<Job | null>(null)
  const [busy, setBusy] = useState(false)
  const [executors, setExecutors] = useState<ExecutorInfo[]>(FALLBACK_EXECUTORS)
  const logRef = useRef<HTMLPreElement>(null)

  useEffect(() => {
    Promise.all([api.verses(), api.meters(), api.voices(), api.getSettings()]).then(([vs, ms, vc, st]) => {
      setVerses(vs); setMeters(ms); setVoices(vc)
      setVoiceId(v => v || vc[0]?.id || '')
      setExecutor(st.executor); setDevice(st.device); setSteps(String(st.steps))
      setVerseId(v => v || vs[0]?.id || '')
    }).catch(e => setErr((e as Error).message))
  }, [])

  useEffect(() => { api.executors().then(setExecutors) }, [])

  useEffect(() => {
    const v = verses.find(x => x.id === verseId)
    if (!v) return
    let stale = false
    api.meterSuggest(v.text).then(s => {
      if (stale) return
      setSugg(s)
      if (s[0]) setMeterId(s[0].meter_id)
    }).catch(() => { if (!stale) setSugg([]) })
    return () => { stale = true }
  }, [verseId, verses])

  const jobId = job?.id
  const final = job ? FINAL.includes(job.status) : true
  useEffect(() => {
    if (jobId === undefined || final) return
    const t = setInterval(() => {
      api.job(jobId).then(setJob).catch(e => setErr((e as Error).message))
    }, 2000)
    return () => clearInterval(t)
  }, [jobId, final])

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight
  }, [job?.log])

  const submit = async () => {
    setErr(''); setBusy(true)
    try {
      const { id } = await api.createJob({
        verse_id: verseId, meter_id: meterId, voice_id: voiceId || undefined,
        executor: executor || undefined, device: device || undefined,
        steps: Number(steps) || undefined, seed: seed.trim() ? Number(seed) : undefined,
      })
      setJob(await api.job(id))
    } catch (e) { setErr((e as Error).message) }
    setBusy(false)
  }

  const cancel = async () => {
    if (!job) return
    try { await api.cancelJob(job.id) } catch (e) { setErr((e as Error).message) }
  }

  const sorted = [...meters].sort((a, b) => Number(!!a.is_prose) - Number(!!b.is_prose))
  const top = sugg[0]
  const running = !!job && !final

  return (
    <div>
      <h1>Generate</h1>
      <div className="gen-tabs" role="group" aria-label="Generate mode">
        <button className="btn secondary" aria-pressed={mode === 'verse'} onClick={() => setMode('verse')}>Library verse</button>
      </div>
      {mode === 'verse' && <>
      <p className="muted">A local render takes several minutes. Keep this page open to follow progress.</p>
      {err && <p className="danger" role="alert">{err}</p>}
      <div className="card">
        <label>Verse
          <select value={verseId} onChange={e => setVerseId(e.target.value)} disabled={running}>
            {verses.map(v => <option key={v.id} value={v.id}>{v.title || v.id}</option>)}
          </select>
        </label>
        <label>Meter {top && meterId === top.meter_id && <em>(suggested)</em>}
          <select value={meterId} onChange={e => setMeterId(e.target.value)} disabled={running}>
            {sorted.map(m => (
              <option key={m.id} value={m.id}>
                {m.name}{m.is_prose ? ' (prose)' : ''}{top?.meter_id === m.id ? ' — suggested' : ''}
              </option>
            ))}
          </select>
        </label>
        {top && <p className="muted" style={{ marginTop: '-.5rem' }}>Suggestion: {top.meter}. {top.reason}</p>}
        <label>Voice
          <select value={voiceId} onChange={e => setVoiceId(e.target.value)} disabled={running}>
            {voices.map(v => <option key={v.id} value={v.id}>{v.name}</option>)}
          </select>
        </label>
        {voices.find(v => v.id === voiceId)?.notice && <p className="muted">{voices.find(v => v.id === voiceId)?.notice}</p>}
        <details style={{ marginBottom: '1rem' }}>
          <summary>Advanced</summary>
          <div style={{ marginTop: '.8rem' }}>
            <label>Executor
              <select value={executor} onChange={e => setExecutor(e.target.value)}>
                {executors.map(x => <option key={x.name} value={x.name}>{x.label || x.name}</option>)}
              </select>
            </label>
            {executors.find(x => x.name === executor)?.description && (
              <p className="muted" style={{ marginTop: '-.5rem' }}>{executors.find(x => x.name === executor)?.description}</p>
            )}
            <label>Device
              <select value={device} onChange={e => setDevice(e.target.value)}>
                <option>cpu</option><option>cuda</option>
              </select>
            </label>
            {executor && executor !== 'local' && device === 'cpu' && (
              <p className="danger" style={{ marginTop: '-.5rem' }}>Use cuda for Colab; cpu will be very slow.</p>
            )}
            <label>Steps<input type="number" min={1} max={64} value={steps} onChange={e => setSteps(e.target.value)} /></label>
            <label>Seed (blank = default)<input type="number" value={seed} onChange={e => setSeed(e.target.value)} /></label>
          </div>
        </details>
        <button className="btn" onClick={submit} disabled={busy || running || !verseId || !meterId}>
          {busy ? 'Submitting…' : 'Generate'}
        </button>
      </div>

      {job && (
        <div className="card">
          <h2>Job #{job.id}: <span className={job.status === 'done' ? 'success' : job.status === 'failed' ? 'danger' : ''}>{job.status}</span></h2>
          <progress value={job.progress} max={1} style={{ width: '100%' }} />
          <div className="muted">{Math.round(job.progress * 100)}%</div>
          <pre ref={logRef} style={{ fontFamily: 'monospace', fontSize: '.8rem', background: 'var(--bg)', border: '1px solid var(--border)', borderRadius: 6, padding: '.6rem', height: 200, overflow: 'auto', whiteSpace: 'pre-wrap' }}>{job.log || ''}</pre>
          {job.status === 'failed' && <p className="danger">{job.error || 'Job failed.'}</p>}
          {running && <button className="btn secondary" onClick={cancel}>Cancel</button>}
          {job.status === 'done' && <Link to={`/learn/${job.id}`}><button className="btn" type="button">Open in Learn</button></Link>}
        </div>
      )}
      </>}
    </div>
  )
}

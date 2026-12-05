import { useState } from 'react'
import { Link } from 'react-router-dom'
import type { PackError } from '../data/errors'
import type { PackSource, PackStatus, VerifyProgress, VerifyReport } from '../data/pack'
import { errorText } from '../player/chantErrors'
import { BAD_PACK_LABEL, formatBytes, PACK_ERRORS, VERIFY_LABEL } from './packUi'
import { usePackStatus } from './usePackStatus'
import './packSettings.css'

function Problem({ error }: { error: PackError }) {
  const { title, help } = PACK_ERRORS[error.code]
  return (
    <div className="pack-problem" role="alert">
      <h2 className="danger">{title}</h2>
      <p>{help}</p>
      <p className="muted">Details: {errorText(error)} [{error.code}]</p>
    </div>
  )
}

function Ready({ s }: { s: Extract<PackStatus, { state: 'ready' }> }) {
  return (
    <>
      <p className="success">Data is ready.</p>
      <dl className="pack-facts">
        <dt>Library</dt><dd>{s.libraryId}</dd>
        <dt>Generation</dt><dd>{s.generation}</dd>
        <dt>Packs</dt><dd>{s.packCount} ({formatBytes(s.totalPackBytes)})</dd>
        <dt>Items</dt><dd>{s.keyCount}</dd>
      </dl>
      {s.badPacks.length > 0 && (
        <div role="alert">
          <p className="danger">Problem packs ({s.badPacks.length}). Items stored in them cannot be opened:</p>
          <ul className="pack-list">
            {s.badPacks.map(b => (
              <li key={b.name}>
                {b.name}: {BAD_PACK_LABEL[b.problem]} (expected {formatBytes(b.expected)}, {b.expected} bytes
                {b.actual !== undefined && `; found ${b.actual} bytes`})
              </li>
            ))}
          </ul>
        </div>
      )}
      {s.notices.length > 0 && (
        <>
          <h3>Notices</h3>
          <ul>{s.notices.map((n, i) => <li key={i}>{n}</li>)}</ul>
        </>
      )}
      <p><Link to="/epics">Open the epics</Link></p>
    </>
  )
}

function Report({ report }: { report: VerifyReport }) {
  const bad = report.files.filter(f => f.result !== 'ok').length
  return (
    <div role="status">
      <p className={report.ok ? 'success' : 'danger'}>
        {report.ok ? `All ${report.files.length} files are intact.` : `${bad} of ${report.files.length} files have problems.`}
      </p>
      <ul className="pack-list">
        {report.files.map(f => (
          <li key={f.name} className={f.result === 'ok' ? undefined : 'danger'}>
            {f.name} ({f.kind}): {VERIFY_LABEL[f.result]}{f.message ? ` (${f.message})` : ''}
          </li>
        ))}
      </ul>
    </div>
  )
}

type Verify =
  | { kind: 'running'; progress: VerifyProgress | null }
  | { kind: 'done'; report: VerifyReport }
  | { kind: 'failed'; message: string }

/** The data folder screen of the offline app. */
export default function PackSettings({ source }: { source: PackSource }) {
  const status = usePackStatus(source)
  const [busy, setBusy] = useState(false)
  const [verify, setVerify] = useState<Verify | null>(null)
  const folder = status.state === 'ready' || status.state === 'error' ? status.folder : undefined
  const loading = status.state === 'loading'

  const change = async (action: () => Promise<PackStatus>) => {
    setBusy(true); setVerify(null)
    try { await action() } finally { setBusy(false) } // pickFolder and reload never reject
  }
  const runVerify = async () => {
    setBusy(true); setVerify({ kind: 'running', progress: null })
    try {
      const report = await source.verifyAll(progress => setVerify({ kind: 'running', progress }))
      setVerify({ kind: 'done', report })
    } catch (e) {
      setVerify({ kind: 'failed', message: errorText(e) })
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <h1>Settings</h1>
      <div className="card">
        <h2>Data folder</h2>
        <p>{folder ? <>Folder: <strong>{folder}</strong></> : <span className="muted">No folder name available.</span>}</p>
        <div className="pack-actions">
          <button type="button" className="btn" disabled={busy || loading} onClick={() => change(source.pickFolder)}>
            {folder ? 'Change folder' : 'Choose folder'}
          </button>
          <button type="button" className="btn secondary" disabled={busy || loading} onClick={() => change(source.reload)}>Reload</button>
          <button type="button" className="btn secondary" disabled={busy || status.state !== 'ready'} onClick={runVerify}>Verify data</button>
        </div>
        {(loading || status.state === 'closed') && <p className="muted" role="status">Opening the data folder…</p>}
        {status.state === 'error' && <Problem error={status.error} />}
        {status.state === 'ready' && <Ready s={status} />}
      </div>
      {verify && (
        <div className="card">
          <h2>Data check</h2>
          {verify.kind === 'running' && (
            <div role="status">
              <progress className="pack-progress" value={verify.progress?.bytesDone ?? 0} max={verify.progress?.bytesTotal || 1} />
              <p className="muted">
                {verify.progress
                  ? `Checked ${verify.progress.done} of ${verify.progress.total} files${verify.progress.name ? `; now ${verify.progress.name}` : ''}`
                  : 'Starting…'}
              </p>
            </div>
          )}
          {verify.kind === 'done' && <Report report={verify.report} />}
          {verify.kind === 'failed' && <p className="danger" role="alert">The check stopped: {verify.message}</p>}
        </div>
      )}
      <p className="muted">Notice: the voice is synthetic (AI-generated), not a human reciter.</p>
    </>
  )
}

import { useEffect, useState } from 'react'
import { api } from '../../api'
import type { Alignment, AudioRef, Verse } from '../../types'
import ChantPlayer from '../../player/ChantPlayer'
import { alignmentProblem, errorText } from '../../player/chantErrors'

type State = { kind: 'loading' } | { kind: 'error'; msg: string }
  | { kind: 'ready'; verse: Verse; alignment: Alignment | null; alignmentError: string | null }

/** The Learn page's player (highlighted text, controls, word meanings) inside a verse card. Mounted only for the
 *  one verse whose player is open; mount it with a key per verse and job. */
export default function InlineChant({ verseId, audio, onReady }: {
  verseId: string; audio: AudioRef; onReady: (ready: boolean) => void
}) {
  const [s, setS] = useState<State>({ kind: 'loading' })

  useEffect(() => {
    let dead = false
    let alignmentError: string | null = null
    Promise.all([
      api.verse(verseId),
      api.alignment(audio.job_id).catch((e: unknown) => { alignmentError = alignmentProblem(e); return null }),
    ])
      .then(([verse, alignment]) => { if (!dead) setS({ kind: 'ready', verse, alignment, alignmentError }) })
      .catch((e: unknown) => { if (!dead) setS({ kind: 'error', msg: errorText(e) }) })
    return () => { dead = true }
  }, [verseId, audio.job_id])

  return (
    <div className="ep-chant">
      {s.kind === 'ready' && (
        <ChantPlayer jobId={audio.job_id} alignment={s.alignment} alignmentError={s.alignmentError}
          meanings={s.verse.meanings} lines={s.verse.text} onReady={onReady} />
      )}
      {s.kind === 'error' && <p className="danger" role="alert">Could not load the chant: {s.msg}</p>}
      {s.kind === 'loading' && <p className="muted" role="status">Loading chant…</p>}
    </div>
  )
}

import { useEffect, useState } from 'react'
import { useAudioSrc } from '../data/useAudioSrc'
import type { Alignment, Meanings } from '../types'
import { errorText } from './chantErrors'
import { MeaningPlayer } from './MeaningPanel'

interface Props {
  jobId: number
  alignment: Alignment | null
  /** Why the alignment could not be loaded, if that is worth reporting. */
  alignmentError?: string | null
  meanings?: Meanings
  /** Text of the chant, shown by the plain player (no alignment) once the audio is ready. */
  lines: string[]
  /** True once the audio can play; from then on this component shows the chant text itself, so the caller may
   *  hide its own copy. False again on failure and on unmount. Pass a stable function. */
  onReady?: (ready: boolean) => void
  /** Start playing as soon as the audio is loaded. */
  autoPlay?: boolean
  /** Shown as a Retry button next to an audio error; should remount this component. */
  onRetry?: () => void
}

/** The player of one job: resolves the audio URL (released on unmount) and shows the highlighting player, or a
 *  plain player when there is no alignment. To retry after an error, remount. */
export default function ChantPlayer({ jobId, alignment, alignmentError, meanings, lines, onReady, autoPlay, onRetry }: Props) {
  const { src, error } = useAudioSrc(jobId)
  const [loaded, setLoaded] = useState<string | null>(null)
  const [broken, setBroken] = useState<string | null>(null)
  const failed = !!src && broken === src
  const ready = !!src && loaded === src && !failed

  useEffect(() => {
    if (!ready) return
    onReady?.(true)
    return () => onReady?.(false)
  }, [ready, onReady])

  const retry = onRetry && <> <button type="button" className="btn secondary" onClick={onRetry}>Retry</button></>
  if (error) return <p className="danger" role="alert">Could not load the audio: {errorText(error)}{retry}</p>
  if (failed) return <p className="danger" role="alert">Could not play the audio of job {jobId}.{retry}</p>
  if (!src) return <p className="muted" role="status">Loading audio…</p>
  const onAudioReady = () => setLoaded(src)
  const onAudioError = () => setBroken(src)
  if (alignment) {
    return <MeaningPlayer src={src} alignment={alignment} meanings={meanings} autoPlay={autoPlay}
      onAudioReady={onAudioReady} onAudioError={onAudioError} />
  }
  return (
    <>
      {ready && <div className="card">{lines.map((l, i) => <div key={i} className="devanagari">{l}</div>)}</div>}
      <p className="muted">Word highlighting is unavailable for this chant; plain player shown.</p>
      {alignmentError && <p className="danger" role="alert">{alignmentError}</p>}
      <audio controls preload="metadata" src={src} style={{ width: '100%', maxWidth: 480 }}
        onLoadedMetadata={e => {
          // a refused play() leaves the controls for the user
          if (autoPlay) void e.currentTarget.play()?.catch(() => {})
          onAudioReady?.()
        }} onError={onAudioError} />
    </>
  )
}

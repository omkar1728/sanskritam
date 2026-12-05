import { useEffect, useState } from 'react'
import { resolveAudio } from '../api'
import { AUDIO_IDLE, AUDIO_LOADING, watchAudio, type AudioState } from './watchAudio'

export type { AudioState } from './watchAudio'

/** The audio URL of a job. Pass null to load nothing (e.g. before "tap to play"). The URL is released on
 *  unmount and when jobId changes. To retry or pick up reloaded data, go through null or remount. */
export function useAudioSrc(jobId: number | null): AudioState {
  const [result, setResult] = useState<{ jobId: number; state: AudioState } | null>(null)
  useEffect(() => {
    if (jobId == null) return
    const stop = watchAudio(resolveAudio, jobId, state => setResult({ jobId, state }))
    return () => {
      stop()
      setResult(null) // never hand out a released URL again
    }
  }, [jobId])
  if (jobId == null) return AUDIO_IDLE
  return result?.jobId === jobId ? result.state : AUDIO_LOADING
}

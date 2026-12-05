import type { AudioHandle } from './source'

export interface AudioState { src: string | null; loading: boolean; error: Error | null }

export const AUDIO_IDLE: AudioState = { src: null, loading: false, error: null }
export const AUDIO_LOADING: AudioState = { src: null, loading: true, error: null }

/** Resolve audio for one component lifetime: reports the result once; the returned cleanup releases the URL,
 *  also when it arrives after the cleanup. */
export function watchAudio(
  resolve: (jobId: number) => Promise<AudioHandle>, jobId: number, onState: (s: AudioState) => void,
): () => void {
  let dead = false
  let handle: AudioHandle | null = null
  resolve(jobId).then(
    h => {
      if (dead) return h.release()
      handle = h
      onState({ src: h.url, loading: false, error: null })
    },
    (e: unknown) => {
      if (!dead) onState({ src: null, loading: false, error: e instanceof Error ? e : new Error(String(e)) })
    },
  )
  return () => {
    dead = true
    handle?.release()
    handle = null
  }
}

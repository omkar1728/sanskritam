import type { DataSource } from './source'

/** fetch against the backend; used for all requests (reads and writes) in the web app. */
export async function webRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const headers: Record<string, string> = init?.body ? { 'Content-Type': 'application/json' } : {}
  const r = await fetch(path, { ...init, headers })
  if (!r.ok) {
    let msg = `${r.status} ${r.statusText}`
    try {
      const d = (await r.json()).detail
      if (d) msg = typeof d === 'string' ? d : JSON.stringify(d)
    } catch { /* non-JSON body */ }
    throw new Error(msg)
  }
  return r.json() as Promise<T>
}

/** Legacy bundled-data app: map '/api/X' to the static file '/data/X.json'. */
export function staticPath(path: string): string {
  return '/data/' + path.replace(/^\/api\//, '').split('?')[0] + '.json'
}

export const webAudioUrl = (jobId: number) => `/api/jobs/${jobId}/audio.mp3`
export const bundledAudioUrl = (jobId: number) => `/data/jobs/${jobId}/audio.mp3`

const fixedAudio = (url: string) => Promise.resolve({ url, release: () => {} })

export const webSource: DataSource = {
  getJson: <T>(path: string) => webRequest<T>(path),
  audio: jobId => fixedAudio(webAudioUrl(jobId)),
}

export const bundledSource: DataSource = {
  async getJson<T>(path: string) {
    const r = await fetch(staticPath(path))
    if (!r.ok) throw new Error(`${r.status} ${r.statusText}`)
    return r.json() as Promise<T>
  },
  audio: jobId => fixedAudio(bundledAudioUrl(jobId)),
}

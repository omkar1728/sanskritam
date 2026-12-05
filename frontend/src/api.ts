import { createPackSource, type PackSource } from './data/pack'
import { SlokaData } from './data/plugin'
import type { AudioHandle, DataSource } from './data/source'
import { bundledAudioUrl, bundledSource, staticPath, webAudioUrl, webRequest, webSource } from './data/web'
import type {
  Alignment, ChantMap, CreateJob, EpicSummary, KandaSummary, SargaSummary, SargaDetail, ExecutorHealth, ExecutorInfo, Job, MeaningsUpdate, Meter, MeterSuggestion, NewVerse, Settings, SettingsUpdate, Verse, Voice,
} from './types'

/** 'web' talks to the backend. The offline app reads the pack folder (VITE_STANDALONE=1) or, in the legacy
 *  build, static files bundled in the APK (VITE_STANDALONE=bundled). */
export const DATA_MODE: 'web' | 'pack' | 'bundled' = import.meta.env.VITE_STANDALONE === '1' ? 'pack'
  : import.meta.env.VITE_STANDALONE === 'bundled' ? 'bundled' : 'web'
export const STANDALONE = DATA_MODE !== 'web'
const OFFLINE_MSG = 'Not available in the offline app: needs the desktop backend'

/** The pack library (status, folder choice, reload, verify); null unless DATA_MODE is 'pack'. */
export const packSource: PackSource | null = DATA_MODE === 'pack' ? createPackSource(SlokaData) : null
export const dataSource: DataSource = packSource ?? (DATA_MODE === 'bundled' ? bundledSource : webSource)

export { staticPath }

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  if (!STANDALONE) return webRequest<T>(path, init)
  if (init?.method && init.method !== 'GET') throw new Error(OFFLINE_MSG)
  return dataSource.getJson<T>(path)
}
const post = <T>(p: string, b?: unknown) => req<T>(p, { method: 'POST', body: JSON.stringify(b ?? {}) })

export const FALLBACK_EXECUTORS: ExecutorInfo[] = [
  { name: 'local', label: 'Local', description: 'Render on this machine.' },
]

export const api = {
  executors: () => req<ExecutorInfo[]>('/api/executors').catch(() => FALLBACK_EXECUTORS),
  meters: () => req<Meter[]>('/api/meters'),
  voices: () => req<Voice[]>('/api/voices'),
  verses: () => req<Verse[]>('/api/verses'),
  verse: (id: string) => req<Verse>(`/api/verses/${encodeURIComponent(id)}`),
  saveMeanings: (id: string, b: MeaningsUpdate) =>
    req<unknown>(`/api/verses/${encodeURIComponent(id)}/meanings`, { method: 'PUT', body: JSON.stringify(b) }),
  addVerse: (v: NewVerse) => post<{ id: string }>('/api/verses', v),
  meterSuggest: (text: string[] | string) => post<MeterSuggestion>('/api/meter-suggest', { text }).then(s => [s]),
  getSettings: () => req<Settings>('/api/settings'),
  putSettings: (s: SettingsUpdate) => req<Settings>('/api/settings', { method: 'PUT', body: JSON.stringify(s) }),
  executorHealth: (name: string) => req<ExecutorHealth>(`/api/executors/${encodeURIComponent(name)}/health`),
  jobs: () => req<Job[]>('/api/jobs'),
  createJob: (j: CreateJob) => post<{ id: number }>('/api/jobs', j),
  job: (id: number) => req<Job>(`/api/jobs/${id}`),
  cancelJob: (id: number) => post<{ ok: boolean }>(`/api/jobs/${id}/cancel`),
  epics: () => req<EpicSummary[]>('/api/epics'),
  epicKandas: (e: string) => req<KandaSummary[]>(`/api/epics/${e}/kandas`),
  ramayanaKandas: () => req<KandaSummary[]>('/api/epics/ramayana/kandas'),
  epicSargas: (e: string, k: number) => req<SargaSummary[]>(`/api/epics/${e}/kandas/${k}/sargas`),
  epicSarga: (e: string, k: number, s: number) => req<SargaDetail>(`/api/epics/${e}/kandas/${k}/sargas/${s}`),
  ramayanaSargas: (k: number) => req<SargaSummary[]>(`/api/epics/ramayana/kandas/${k}/sargas`),
  ramayanaSarga: (k: number, s: number) => req<SargaDetail>(`/api/epics/ramayana/kandas/${k}/sargas/${s}`),
  alignment: (id: number) => req<Alignment>(`/api/jobs/${id}/alignment`),
  /** Audio of the verses of one sarga, keyed by library verse id `{e}-{epic verse id}`. Look ids up in it: outside
   *  pack mode the map is derived from verses() and also holds other sargas' verses. */
  chants: async (e: string, k: number, s: number): Promise<ChantMap> => {
    if (DATA_MODE === 'pack') return req<ChantMap>(`/api/epics/${e}/kandas/${k}/sargas/${s}/chants`)
    const verses = await api.verses()
    return Object.fromEntries(verses.filter(v => v.audio?.length).map(v => [v.id, v.audio]))
  },
}
/** Audio URL of a job plus its release(); works in every mode. React: use useAudioSrc (data/useAudioSrc). */
export const resolveAudio = (jobId: number): Promise<AudioHandle> => dataSource.audio(jobId)

/** @deprecated No synchronous URL exists in pack mode (this returns a path that will not play there). */
export const audioUrl = (jobId: number) => STANDALONE ? bundledAudioUrl(jobId) : webAudioUrl(jobId)

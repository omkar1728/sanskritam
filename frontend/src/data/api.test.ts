import { afterEach, describe, expect, it, vi } from 'vitest'

const getJson = vi.hoisted(() => vi.fn())
vi.mock('./pack', () => ({ createPackSource: () => ({ getJson, audio: async () => ({ url: 'blob:fixture', release() {} }) }) }))

afterEach(() => { vi.unstubAllEnvs(); vi.unstubAllGlobals(); vi.resetModules(); getJson.mockReset() })

async function load(mode: string) {
  vi.stubEnv('VITE_STANDALONE', mode)
  return import('../api')
}
function stubFetch(body: unknown) {
  const f = vi.fn<typeof fetch>(async () => new Response(JSON.stringify(body)))
  vi.stubGlobal('fetch', f)
  return f
}
const REF = { job_id: 1, meter_id: 'm', voice_id: 'v', steps: 1, duration: 1.5 }

describe('web mode (unchanged)', () => {
  it('keeps URLs, headers and audio URLs', async () => {
    const f = stubFetch([])
    const { api, audioUrl, resolveAudio, packSource, STANDALONE } = await load('')
    expect([STANDALONE, packSource]).toEqual([false, null])
    await api.verse('a b')
    expect(f).toHaveBeenLastCalledWith('/api/verses/a%20b', { headers: {} })
    await api.epicSarga('ramayana', 1, 2)
    expect(f).toHaveBeenLastCalledWith('/api/epics/ramayana/kandas/1/sargas/2', { headers: {} })
    await api.cancelJob(4)
    expect(f).toHaveBeenLastCalledWith('/api/jobs/4/cancel', { method: 'POST', body: '{}', headers: { 'Content-Type': 'application/json' } })
    expect(audioUrl(7)).toBe('/api/jobs/7/audio.mp3')
    expect((await resolveAudio(7)).url).toBe('/api/jobs/7/audio.mp3')
  })
  it('shows the API error detail', async () => {
    vi.stubGlobal('fetch', async () => new Response('{"detail":"FIXTURE detail"}', { status: 400 }))
    const { api } = await load('')
    await expect(api.meters()).rejects.toThrow('FIXTURE detail')
  })
  it('derives chants from verses()', async () => {
    const f = stubFetch([{ id: 'ramayana-a', audio: [REF] }, { id: 'ramayana-b', audio: [] }])
    const { api } = await load('')
    expect(await api.chants('ramayana', 1, 1)).toEqual({ 'ramayana-a': [REF] })
    expect(f).toHaveBeenCalledWith('/api/verses', { headers: {} })
  })
})

describe('offline modes', () => {
  it('pack: GETs go to the data source, writes are refused', async () => {
    const f = stubFetch(null)
    getJson.mockResolvedValue({})
    const { api, resolveAudio, DATA_MODE } = await load('1')
    expect(DATA_MODE).toBe('pack')
    await api.chants('ramayana', 1, 3)
    expect(getJson).toHaveBeenLastCalledWith('/api/epics/ramayana/kandas/1/sargas/3/chants')
    await api.job(5)
    expect(getJson).toHaveBeenLastCalledWith('/api/jobs/5')
    await expect(api.cancelJob(5)).rejects.toThrow('Not available in the offline app')
    await expect(api.putSettings({})).rejects.toThrow('Not available in the offline app')
    expect((await resolveAudio(1)).url).toBe('blob:fixture')
    expect(f).not.toHaveBeenCalled()
  })
  it('bundled (legacy): static files', async () => {
    const f = stubFetch([])
    const { api, audioUrl, resolveAudio } = await load('bundled')
    await api.meters()
    expect(f).toHaveBeenLastCalledWith('/data/meters.json')
    expect(audioUrl(2)).toBe('/data/jobs/2/audio.mp3')
    expect((await resolveAudio(2)).url).toBe('/data/jobs/2/audio.mp3')
  })
})

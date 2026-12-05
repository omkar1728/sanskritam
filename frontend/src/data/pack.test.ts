/// <reference types="node" />
import { createHash } from 'node:crypto'
import { appendFileSync, cpSync, mkdtempSync, readdirSync, readFileSync, rmSync, truncateSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { gunzipSync, gzipSync } from 'node:zlib'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { FakePlugin } from './fakePlugin'
import { createPackSource, isSetupError, PackError, pathToKey, type PackSource, type PackStatus } from './pack'
import { watchAudio, type AudioState } from './watchAudio'

// The golden library is FIXTURE data (Android/tests/make_golden.py): no verse text, no real audio.
const GOLDEN = fileURLToPath(new URL('../../../Android/tests/fixtures/golden', import.meta.url))
interface Expected { codec: string; size: number; sha256: string; json?: unknown }
const expected = JSON.parse(readFileSync(join(GOLDEN, 'expected.json'), 'utf8')).keys as Record<string, Expected>

let dir: string
let plugin: FakePlugin
let created: Map<string, Blob>
let revoked: string[]

beforeEach(() => {
  dir = mkdtempSync(join(tmpdir(), 'sloka-pack-'))
  cpSync(join(GOLDEN, 'library'), dir, { recursive: true })
  plugin = new FakePlugin(dir)
  created = new Map()
  revoked = []
})
afterEach(() => rmSync(dir, { recursive: true, force: true }))

function source(audioCacheSize?: number): PackSource {
  let n = 0
  return createPackSource(plugin, {
    audioCacheSize,
    createUrl: blob => { const url = `blob:fixture-${++n}`; created.set(url, blob); return url },
    revokeUrl: url => { revoked.push(url) },
  })
}

const manifest = () => JSON.parse(readFileSync(join(dir, 'manifest.json'), 'utf8'))
const writeManifest = (m: unknown) => writeFileSync(join(dir, 'manifest.json'), JSON.stringify(m))
type Idx = { entries: Record<string, [string, number, number, string, number, string]> } & Record<string, unknown>
/** Rewrite one index (keeping the manifest's size for it right). */
function editIndex(book: string, edit: (index: Idx) => void) {
  const m = manifest()
  const info = m.indexes.find((i: { book: string }) => i.book === book)
  const index = JSON.parse(gunzipSync(readFileSync(join(dir, info.name))).toString()) as Idx
  edit(index)
  const bytes = gzipSync(JSON.stringify(index))
  writeFileSync(join(dir, info.name), bytes)
  info.bytes = bytes.length
  info.sha256 = createHash('sha256').update(bytes).digest('hex')
  writeManifest(m)
}
function entryOf(key: string) {
  for (const f of manifest().indexes) {
    const e = (JSON.parse(gunzipSync(readFileSync(join(dir, f.name))).toString()) as Idx).entries[key]
    if (e) return { pack: e[0], off: e[1], len: e[2] }
  }
  throw new Error(`no ${key}`)
}
function corrupt(key: string) {
  const { pack, off } = entryOf(key)
  const bytes = readFileSync(join(dir, pack))
  bytes[off + 1] ^= 0xff
  writeFileSync(join(dir, pack), bytes)
}

async function errorOf(p: Promise<unknown>): Promise<PackError> {
  const e = await p.then(() => { throw new Error('expected a rejection') }, (x: unknown) => x)
  expect(e).toBeInstanceOf(PackError)
  return e as PackError
}
function statusError(s: PackStatus): PackError {
  if (s.state !== 'error') throw new Error(`status is ${s.state}`)
  return s.error
}
async function expectLibraryError(code: string) {
  const s = source()
  const error = statusError(await s.open())
  expect(error.code).toBe(code)
  expect(isSetupError(error)).toBe(true)
  expect((await errorOf(s.getJson('/api/epics'))).code).toBe(code)
  expect((await errorOf(s.audio(1))).code).toBe(code)
  return error
}

describe('golden library', () => {
  it('reads every key exactly', async () => {
    const s = source(10)
    for (const [key, want] of Object.entries(expected)) {
      const audio = /^jobs\/(\d+)\/audio\.mp3$/.exec(key)
      if (!audio) {
        expect(await s.getJson('/api/' + key), key).toEqual(want.json)
        continue
      }
      const handle = await s.audio(Number(audio[1]))
      const blob = created.get(handle.url)!
      expect(blob.type).toBe('audio/mpeg')
      const bytes = Buffer.from(await blob.arrayBuffer())
      expect(bytes.length).toBe(want.size)
      expect(createHash('sha256').update(bytes).digest('hex')).toBe(want.sha256)
    }
  })
  it('passes the CRC of every entry and uses the codec', async () => {
    const s = source()
    await s.getJson('/api/meters')
    await s.audio(3)
    const entryReads = plugin.reads.filter(r => r.name.endsWith('.slpk'))
    expect(entryReads.map(r => [typeof r.crc32, !!r.gzip, !!r.text])).toEqual([['number', true, false], ['number', false, false]])
  })
  it('reports status and notifies, loading the indexes once', async () => {
    const s = source()
    expect(s.getStatus()).toEqual({ state: 'closed' })
    const states: string[] = []
    const stop = s.subscribe(() => states.push(s.getStatus().state))
    await Promise.all([s.getJson('/api/epics'), s.getJson('/api/voices'), s.open()])
    stop()
    expect(states).toEqual(['loading', 'ready'])
    expect(s.getStatus()).toMatchObject({
      state: 'ready', folder: 'FIXTURE folder', libraryId: 'fixture-golden', generation: 1, leadMs: 400,
      notices: manifest().notices, packCount: 3, keyCount: Object.keys(expected).length, badPacks: [],
    })
    expect(s.getStatus()).toBe(s.getStatus())
    expect(plugin.reads.filter(r => r.name === 'manifest.json')).toHaveLength(1)
    expect(plugin.reads.filter(r => r.name.startsWith('index-'))).toHaveLength(2)
  })
  it('maps paths to keys and ignores unlisted files', async () => {
    expect(pathToKey('/api/verses/a%20b?x=1')).toBe('verses/a b')
    writeFileSync(join(dir, 'index-9-old.json.gz'), 'junk')
    expect(await source().getJson('/api/verses/ramayana%2Dfixture-001-001?q=1')).toEqual(expected['verses/ramayana-fixture-001-001'].json)
  })
})

describe('library errors', () => {
  it.each([['none', 'NO_FOLDER'], ['lost', 'PERMISSION_LOST'], ['unsupported', 'UNSUPPORTED_PROVIDER']] as const)(
    'folder state %s', async (state, code) => {
      plugin.folder = { state }
      await expectLibraryError(code)
    })
  it.each([['NO_PERMISSION', 'PERMISSION_LOST'], ['UNSUPPORTED', 'UNSUPPORTED_PROVIDER'], ['IO', 'IO']] as const)(
    'list rejects %s', async (reason, code) => {
      plugin.fail = m => (m === 'list' ? reason : undefined)
      expect(statusError(await source().open()).code).toBe(code)
    })
  it('manifest missing', async () => {
    rmSync(join(dir, 'manifest.json'))
    await expectLibraryError('NO_MANIFEST')
  })
  it.each([
    ['not JSON', () => writeFileSync(join(dir, 'manifest.json'), '{')],
    ['empty', () => writeFileSync(join(dir, 'manifest.json'), '')],
    ['wrong format', () => writeManifest({ ...manifest(), format: 'x' })],
    ['bad min_reader_version', () => writeManifest({ ...manifest(), min_reader_version: 0 })],
    ['missing field', () => writeManifest({ ...manifest(), lead_ms: undefined })],
    ['bad notices', () => writeManifest({ ...manifest(), notices: [1] })],
    ['path in pack name', () => { const m = manifest(); m.packs[0].name = '../x.slpk'; writeManifest(m) }],
    ['bad hash', () => { const m = manifest(); m.packs[0].sha256 = 'AB'; writeManifest(m) }],
    ['duplicate pack', () => { const m = manifest(); m.packs.push(m.packs[0]); writeManifest(m) }],
    ['wrong index name', () => { const m = manifest(); m.indexes[0].name = 'index-2-common.json.gz'; writeManifest(m) }],
  ])('bad manifest: %s', async (_name, damage) => {
    damage()
    await expectLibraryError('BAD_MANIFEST')
  })
  it('newer library says app too old, before other checks', async () => {
    writeManifest({ format: 'sloka-offline-pack', min_reader_version: 2 })
    await expectLibraryError('INCOMPATIBLE_VERSION')
  })
  const common = () => join(dir, manifest().indexes[0].name)
  it.each([
    ['missing', () => rmSync(common())],
    ['wrong size', () => appendFileSync(common(), 'x')],
    ['damaged', () => { const b = readFileSync(common()); b.fill(0, 10, 40); writeFileSync(common(), b) }],
    ['other generation', () => editIndex('common', i => { i.generation = 7 })],
    ['unknown pack', () => editIndex('common', i => { i.entries.epics[0] = 'pack-9999-00000000.slpk' })],
    ['range outside pack', () => editIndex('common', i => { i.entries.epics[2] = 1e9 })],
    ['short entry', () => editIndex('common', i => { i.entries.epics.pop() })],
    ['key in two indexes', () => editIndex('common', i => { i.entries['jobs/1'] = i.entries.epics })],
  ])('bad index: %s', async (_name, damage) => {
    damage()
    expect((await expectLibraryError('BAD_INDEX')).file).toMatch(/^index-/)
  })
  it('remembers a failure until reload', async () => {
    plugin.folder = { state: 'none' }
    const s = source()
    await s.open()
    plugin.folder = { state: 'ok' }
    expect((await errorOf(s.getJson('/api/epics'))).code).toBe('NO_FOLDER')
    expect((await s.reload()).state).toBe('ready')
  })
  it('pickFolder reloads; no picker is unsupported', async () => {
    plugin.folder = { state: 'none' }
    const s = source()
    await s.open()
    plugin.picked = { state: 'ok', name: 'FIXTURE picked' }
    expect(await s.pickFolder()).toMatchObject({ state: 'ready', folder: 'FIXTURE picked' })
    plugin.picked = { state: 'unsupported' }
    expect(statusError(await s.pickFolder()).code).toBe('UNSUPPORTED_PROVIDER')
    expect((await errorOf(s.getJson('/api/epics'))).code).toBe('UNSUPPORTED_PROVIDER')
  })
})

describe('request errors', () => {
  const AUDIO = 'jobs/3/audio.mp3'
  it('item not in data', async () => {
    const s = source()
    const e = await errorOf(s.getJson('/api/verses'))
    expect([e.code, e.key]).toEqual(['NOT_IN_DATA', 'verses'])
    expect(isSetupError(e)).toBe(false)
    expect((await errorOf(s.audio(99))).code).toBe('NOT_IN_DATA')
    expect((await errorOf(s.getJson('/api/toString'))).code).toBe('NOT_IN_DATA')
  })
  it.each([
    ['PACK_MISSING', 'missing', (p: string) => rmSync(p)],
    ['PACK_TRUNCATED', 'truncated', (p: string) => truncateSync(p, 20)],
    ['PACK_CORRUPT', 'wrong_size', (p: string) => appendFileSync(p, 'x')],
  ] as const)('%s found on open leaves other packs readable', async (code, problem, damage) => {
    const { pack } = entryOf(AUDIO)
    expect(entryOf('epics').pack).not.toBe(pack)
    damage(join(dir, pack))
    const s = source()
    expect(await s.open()).toMatchObject({ state: 'ready', badPacks: [{ name: pack, problem }] })
    const e = await errorOf(s.audio(3))
    expect([e.code, e.file, e.key]).toEqual([code, pack, AUDIO])
    expect(e.message).toContain(pack)
    expect(await s.getJson('/api/epics')).toEqual(expected.epics.json)
  })
  it('pack removed or cut after open', async () => {
    const s = source()
    await s.open()
    const { pack } = entryOf(AUDIO)
    truncateSync(join(dir, pack), 20)
    expect((await errorOf(s.audio(3))).code).toBe('PACK_CORRUPT') // BAD_RANGE
    plugin.fail = () => 'SHORT_READ'
    expect((await errorOf(s.audio(3))).code).toBe('PACK_TRUNCATED')
    plugin.fail = () => undefined
    rmSync(join(dir, pack))
    expect((await errorOf(s.audio(3))).code).toBe('PACK_MISSING')
    expect(s.getStatus().state).toBe('ready')
  })
  it('CRC mismatch fails only that item; the failure is not cached', async () => {
    const good = readFileSync(join(dir, entryOf(AUDIO).pack))
    corrupt(AUDIO)
    const s = source()
    const e = await errorOf(s.audio(3))
    expect([e.code, e.key]).toEqual(['PACK_CORRUPT', AUDIO])
    expect(created.size).toBe(0)
    writeFileSync(join(dir, entryOf(AUDIO).pack), good)
    expect((await s.audio(3)).url).toBeTruthy()
    corrupt('meters')
    expect((await errorOf(s.getJson('/api/meters'))).file).toBe(entryOf('meters').pack)
  })
  it('invalid JSON is a corrupt item', async () => {
    const s = source()
    await s.open()
    plugin.readSlice = async () => ({ data: '{"cut' })
    const e = await errorOf(s.getJson('/api/meters'))
    expect([e.code, e.key]).toEqual(['PACK_CORRUPT', 'meters'])
  })
  it('compressed or short audio is refused', async () => {
    editIndex('ramayana-k1', i => { i.entries[AUDIO][3] = 'gz' })
    const s = source()
    expect((await errorOf(s.audio(3))).code).toBe('PACK_CORRUPT')
    plugin.readSlice = async () => ({ data: 'AAAA' })
    expect((await errorOf(s.audio(1))).code).toBe('PACK_TRUNCATED')
  })
  it('NO_PERMISSION on a read returns to the setup state and drops cached audio', async () => {
    const s = source()
    const handle = await s.audio(1)
    handle.release()
    plugin.fail = m => (m === 'readSlice' ? 'NO_PERMISSION' : undefined)
    expect((await errorOf(s.getJson('/api/epics'))).code).toBe('PERMISSION_LOST')
    expect(statusError(s.getStatus()).code).toBe('PERMISSION_LOST')
    expect(revoked).toEqual([handle.url])
    expect((await errorOf(s.audio(1))).code).toBe('PERMISSION_LOST')
    plugin.fail = () => undefined
    expect((await s.reload()).state).toBe('ready')
  })
})

describe('audio cache', () => {
  const audioReads = () => plugin.reads.filter(r => r.name.endsWith('.slpk')).length
  it('shares one URL, reuses it after release and evicts the least recently used', async () => {
    const s = source(2)
    const [a, b] = await Promise.all([s.audio(1), s.audio(1)])
    expect(a.url).toBe(b.url)
    expect(audioReads()).toBe(1)
    a.release(); b.release()
    const c = await s.audio(2); c.release()
    ;(await s.audio(1)).release() // 1 is now the most recent
    expect(audioReads()).toBe(2)
    ;(await s.audio(3)).release()
    expect(revoked).toEqual([c.url])
  })
  it('never revokes a URL in use; double release is harmless', async () => {
    const s = source(1)
    const a = await s.audio(1)
    const a2 = await s.audio(1)
    const b = await s.audio(3)
    expect(revoked).toEqual([])
    a.release(); a.release()
    expect(revoked).toEqual([])
    a2.release()
    expect(revoked).toEqual([a.url])
    b.release()
    expect(revoked).toEqual([a.url])
  })
  it('with no capacity revokes on the last release', async () => {
    const s = source(0)
    const [a, b] = await Promise.all([s.audio(1), s.audio(1)])
    a.release()
    expect(revoked).toEqual([])
    b.release()
    expect(revoked).toEqual([a.url])
  })
  it('reload revokes idle URLs now and held ones on release', async () => {
    const s = source()
    const held = await s.audio(1)
    const idle = await s.audio(3); idle.release()
    const inFlight = s.audio(2)
    await s.reload()
    expect(revoked).toContain(idle.url)
    expect(revoked).not.toContain(held.url)
    const late = await inFlight
    held.release(); late.release()
    expect(revoked).toContain(held.url)
    expect((await s.audio(1)).url).not.toBe(held.url)
  })
  it('watchAudio reports, and releases also after an early cleanup', async () => {
    const s = source(0)
    const seen: AudioState[] = []
    const stop = watchAudio(s.audio, 1, x => seen.push(x))
    await expect.poll(() => seen.length).toBe(1)
    stop()
    expect(revoked).toEqual([seen[0].src])
    watchAudio(s.audio, 3, x => seen.push(x))()
    await expect.poll(() => revoked.length).toBe(2)
    watchAudio(s.audio, 99, x => seen.push(x))
    await expect.poll(() => seen.length).toBe(2)
    expect((seen[1].error as PackError).code).toBe('NOT_IN_DATA')
  })
})

describe('verifyAll', () => {
  it('hashes every listed file with progress', async () => {
    const seen: number[] = []
    const report = await source().verifyAll(p => seen.push(p.done))
    expect(report.ok).toBe(true)
    expect(report.files).toHaveLength(readdirSync(dir).length - 1)
    expect(seen).toEqual([0, 1, 2, 3, 4, 5])
  })
  it('finds damaged, resized, missing and unreadable files', async () => {
    const [a, b, c] = manifest().packs.map((p: { name: string }) => p.name)
    const bytes = readFileSync(join(dir, a)); bytes[20] ^= 1; writeFileSync(join(dir, a), bytes)
    appendFileSync(join(dir, b), 'x')
    rmSync(join(dir, c))
    const index = manifest().indexes[0].name
    plugin.fail = (m, name) => (m === 'hashFile' && name === index ? 'IO' : undefined)
    const report = await source().verifyAll()
    expect(report.ok).toBe(false)
    expect(Object.fromEntries(report.files.map(f => [f.name, f.result]))).toMatchObject(
      { [a]: 'hash_mismatch', [b]: 'size_mismatch', [c]: 'missing', [index]: 'error' })
  })
  it('stops on lost permission', async () => {
    plugin.fail = m => (m === 'hashFile' ? 'NO_PERMISSION' : undefined)
    const s = source()
    expect((await errorOf(s.verifyAll())).code).toBe('PERMISSION_LOST')
    expect(s.getStatus().state).toBe('error')
  })
})

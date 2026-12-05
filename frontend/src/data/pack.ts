/** Reader of an offline pack library (Android/PACK_FORMAT.md) over the SlokaData plugin interface. */
import { AudioCache } from './audioCache'
import { PackError, type PackErrorCode } from './errors'
import { addIndex, MANIFEST, parseManifest, type Entry, type ListedFile, type Manifest } from './manifest'
import type { FolderInfo, ReadSliceOptions, SlokaDataPlugin } from './plugin'
import type { AudioHandle, DataSource } from './source'

export { PackError, isSetupError, type PackErrorCode } from './errors'

export interface BadPack {
  name: string
  problem: 'missing' | 'truncated' | 'wrong_size'
  expected: number
  actual?: number
}

export interface PackInfo {
  folder?: string
  libraryId: string
  generation: number
  /** Informational only: alignment times already include it. */
  leadMs: number
  notices: string[]
  packCount: number
  totalPackBytes: number
  keyCount: number
  /** Packs that are missing or have the wrong size. The rest of the library still works. */
  badPacks: BadPack[]
}

export type PackStatus =
  | { state: 'closed' }
  | { state: 'loading' }
  | ({ state: 'ready' } & PackInfo)
  | { state: 'error'; error: PackError; folder?: string }

export interface VerifyProgress {
  /** Files finished, of `total`. */
  done: number
  total: number
  bytesDone: number
  bytesTotal: number
  /** File being hashed now; absent in the final call. */
  name?: string
}
export interface VerifyFile {
  name: string
  kind: 'index' | 'pack'
  result: 'ok' | 'missing' | 'size_mismatch' | 'hash_mismatch' | 'error'
  message?: string
}
export interface VerifyReport { ok: boolean; files: VerifyFile[] }

export interface PackSource extends DataSource {
  /** Snapshot; the same object until something changes (fits useSyncExternalStore). */
  getStatus(): PackStatus
  /** Called after every status change. Returns the unsubscribe function. */
  subscribe(listener: () => void): () => void
  /** Open the library if not tried yet. Never rejects: read the returned status. A failure is remembered
   *  until reload() or pickFolder(). Every getJson/audio call opens the library by itself. */
  open(): Promise<PackStatus>
  /** Read the folder again from scratch (after copying new data). Never rejects. */
  reload(): Promise<PackStatus>
  /** Show the system folder picker, then reload. */
  pickFolder(): Promise<PackStatus>
  /** Hash every listed index and pack. Rejects with PackError if the library cannot be opened. */
  verifyAll(onProgress?: (p: VerifyProgress) => void): Promise<VerifyReport>
}

export interface PackSourceOptions {
  /** Number of audio Blob URLs kept. Default 4. */
  audioCacheSize?: number
  createUrl?: (blob: Blob) => string
  revokeUrl?: (url: string) => void
}

interface Library {
  info: PackInfo
  manifest: Manifest
  entries: Map<string, Entry>
  bad: Map<string, BadPack>
}

const pluginCode = (e: unknown) => (e as { code?: unknown } | null)?.code
const pluginMessage = (e: unknown) => String((e as { message?: unknown } | null)?.message ?? e)

/** A rejected plugin call as a PackError; `other` is used for codes with no meaning of their own here. */
function fromPlugin(e: unknown, other: PackErrorCode, where: { file?: string; key?: string } = {}): PackError {
  if (e instanceof PackError) return e
  const code = pluginCode(e)
  const mapped: PackErrorCode = code === 'NO_PERMISSION' ? 'PERMISSION_LOST'
    : code === 'UNSUPPORTED' ? 'UNSUPPORTED_PROVIDER' : other
  const what = [where.file, where.key && `item ${where.key}`].filter(Boolean).join(', ')
  const text = mapped === 'PERMISSION_LOST' ? 'Access to the data folder was lost. Choose the folder again.'
    : mapped === 'UNSUPPORTED_PROVIDER'
      ? 'This storage location is not supported. Choose a folder in the phone\'s own storage.'
      : `Could not read the data${what ? ` (${what})` : ''}: ${pluginMessage(e)}`
  return new PackError(mapped, text, where)
}

/** Logical key of a GET API path: no '/api/', no query, segments percent-decoded. */
export function pathToKey(path: string): string {
  const bare = path.split('?')[0].replace(/^\/api\//, '').replace(/^\//, '')
  try {
    return bare.split('/').map(decodeURIComponent).join('/')
  } catch {
    return bare
  }
}

export function createPackSource(plugin: SlokaDataPlugin, options: PackSourceOptions = {}): PackSource {
  const createUrl = options.createUrl ?? (blob => URL.createObjectURL(blob))
  const cache = new AudioCache(options.audioCacheSize ?? 4, options.revokeUrl ?? (url => URL.revokeObjectURL(url)))
  const listeners = new Set<() => void>()
  let status: PackStatus = { state: 'closed' }
  let epoch = 0
  let current: Promise<Library> | null = null // kept when it failed, until reset()

  function setStatus(next: PackStatus) {
    status = next
    listeners.forEach(f => f())
  }

  function reset() {
    epoch++
    current = null
    cache.clear()
  }

  async function listSizes(): Promise<Map<string, number>> {
    try {
      return new Map((await plugin.list()).files.map(f => [f.name, f.size]))
    } catch (e) {
      throw fromPlugin(e, pluginCode(e) === 'NOT_FOUND' ? 'PERMISSION_LOST' : 'IO')
    }
  }

  async function load(folder: FolderInfo): Promise<Library> {
    if (folder.state === 'none') throw new PackError('NO_FOLDER', 'No data folder has been chosen yet.')
    if (folder.state === 'lost') {
      throw new PackError('PERMISSION_LOST', 'The data folder can no longer be read. Choose the folder again.')
    }
    if (folder.state === 'unsupported') throw fromPlugin({ code: 'UNSUPPORTED' }, 'IO')
    const sizes = await listSizes()
    const manifestSize = sizes.get(MANIFEST)
    if (manifestSize === undefined) {
      throw new PackError('NO_MANIFEST', `The chosen folder has no ${MANIFEST}.`, { file: MANIFEST })
    }
    let text: string
    try {
      text = (await plugin.readSlice({ name: MANIFEST, offset: 0, length: manifestSize, text: true })).data
    } catch (e) {
      throw fromPlugin(e, 'BAD_MANIFEST', { file: MANIFEST })
    }
    const manifest = parseManifest(text)
    const packSizes = new Map(manifest.packs.map(p => [p.name, p.bytes]))
    const entries = new Map<string, Entry>()
    for (const info of manifest.indexes) {
      const where = { file: info.name }
      if (sizes.get(info.name) !== info.bytes) {
        const why = sizes.has(info.name) ? 'has the wrong size' : 'is missing'
        throw new PackError('BAD_INDEX', `Index file ${info.name} ${why}. Copy the data again.`, where)
      }
      let json: string
      try {
        json = (await plugin.readSlice({ name: info.name, offset: 0, length: info.bytes, gzip: true })).data
      } catch (e) {
        throw fromPlugin(e, 'BAD_INDEX', where)
      }
      addIndex(json, info, manifest, packSizes, entries)
    }
    const bad = new Map<string, BadPack>()
    for (const { name, bytes } of manifest.packs) {
      const actual = sizes.get(name)
      if (actual === undefined) bad.set(name, { name, problem: 'missing', expected: bytes })
      else if (actual !== bytes) {
        bad.set(name, { name, problem: actual < bytes ? 'truncated' : 'wrong_size', expected: bytes, actual })
      }
    }
    return {
      manifest, entries, bad,
      info: {
        folder: folder.name,
        libraryId: manifest.library_id,
        generation: manifest.generation,
        leadMs: manifest.lead_ms,
        notices: manifest.notices,
        packCount: manifest.packs.length,
        totalPackBytes: manifest.packs.reduce((n, p) => n + p.bytes, 0),
        keyCount: entries.size,
        badPacks: [...bad.values()],
      },
    }
  }

  function ensure(): Promise<Library> {
    if (current) return current
    const mine = epoch
    const attempt = (async () => {
      let folder: FolderInfo | undefined
      try {
        folder = await plugin.getFolder().catch(e => { throw fromPlugin(e, 'IO') })
        const library = await load(folder)
        if (mine !== epoch) return ensure() // reloaded meanwhile
        setStatus({ state: 'ready', ...library.info })
        return library
      } catch (e) {
        if (mine !== epoch) return ensure()
        const error = fromPlugin(e, 'IO')
        setStatus({ state: 'error', error, folder: folder?.name })
        throw error
      }
    })()
    current = attempt
    attempt.catch(() => {}) // callers get the rejection; this only avoids "unhandled"
    setStatus({ state: 'loading' })
    return attempt
  }

  const open = () => ensure().then(() => status, () => status)

  function reload() {
    reset()
    return open()
  }

  /** The grant is gone: the whole library goes back to the setup screen. */
  function permissionLost(error: PackError, forEpoch: number) {
    if (forEpoch !== epoch) return
    const folder = status.state === 'ready' ? status.folder : undefined
    reset()
    current = Promise.reject(error)
    current.catch(() => {})
    setStatus({ state: 'error', error, folder })
  }

  async function lookup(key: string) {
    const mine = epoch
    const library = await ensure()
    const entry = library.entries.get(key)
    if (!entry) throw new PackError('NOT_IN_DATA', `Not found in the data: ${key}`, { key })
    const bad = library.bad.get(entry.pack)
    if (bad) {
      const missing = bad.problem === 'missing'
      throw new PackError(missing ? 'PACK_MISSING' : bad.problem === 'truncated' ? 'PACK_TRUNCATED' : 'PACK_CORRUPT',
        missing ? `Data file ${bad.name} is missing from the folder.`
          : `Data file ${bad.name} has the wrong size (${bad.actual} bytes, expected ${bad.expected}).`,
        { file: bad.name, key })
    }
    return { entry, mine }
  }

  async function read(key: string, entry: Entry, mine: number, mode: Pick<ReadSliceOptions, 'gzip' | 'text'>) {
    try {
      const { pack: name, off: offset, len: length, crc32 } = entry
      return (await plugin.readSlice({ name, offset, length, crc32, ...mode })).data
    } catch (e) {
      const code = pluginCode(e)
      const other: PackErrorCode = code === 'NOT_FOUND' ? 'PACK_MISSING'
        : code === 'SHORT_READ' ? 'PACK_TRUNCATED'
          : code === 'CRC_MISMATCH' || code === 'BAD_RANGE' ? 'PACK_CORRUPT' : 'IO'
      const error = fromPlugin(e, other, { file: entry.pack, key })
      if (error.code === 'PERMISSION_LOST') permissionLost(error, mine)
      throw error
    }
  }

  async function getJson<T>(path: string): Promise<T> {
    const key = pathToKey(path)
    const { entry, mine } = await lookup(key)
    const text = await read(key, entry, mine, entry.codec === 'gz' ? { gzip: true } : { text: true })
    try {
      return JSON.parse(text) as T
    } catch {
      throw new PackError('PACK_CORRUPT', `Damaged item ${key} in ${entry.pack}.`, { file: entry.pack, key })
    }
  }

  async function audio(jobId: number): Promise<AudioHandle> {
    const key = `jobs/${jobId}/audio.mp3`
    await ensure() // also makes a cached URL unavailable once the library is unusable
    return cache.get(jobId, async () => {
      const { entry, mine } = await lookup(key)
      const damaged = (code: PackErrorCode, why: string) =>
        new PackError(code, `${why}: ${key} in ${entry.pack}`, { file: entry.pack, key })
      if (entry.codec !== 'raw') throw damaged('PACK_CORRUPT', 'Compressed audio is not supported')
      const base64 = await read(key, entry, mine, {})
      let binary: string
      try { binary = atob(base64) } catch { throw damaged('PACK_CORRUPT', 'Damaged audio transfer') }
      if (binary.length !== entry.len) throw damaged('PACK_TRUNCATED', 'Incomplete audio')
      const bytes = new Uint8Array(binary.length)
      for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i)
      return createUrl(new Blob([bytes], { type: 'audio/mpeg' }))
    })
  }

  async function pickFolder(): Promise<PackStatus> {
    let picked: FolderInfo
    try {
      picked = await plugin.pickFolder()
    } catch (e) {
      reset()
      const error = fromPlugin(e, 'IO')
      current = Promise.reject(error)
      current.catch(() => {})
      setStatus({ state: 'error', error })
      return status
    }
    if (picked.state !== 'unsupported') return reload()
    // no folder picker on this device: getFolder() would only say "none"
    reset()
    const error = fromPlugin({ code: 'UNSUPPORTED' }, 'IO')
    current = Promise.reject(error)
    current.catch(() => {})
    setStatus({ state: 'error', error, folder: picked.name })
    return status
  }

  async function verifyAll(onProgress?: (p: VerifyProgress) => void): Promise<VerifyReport> {
    const mine = epoch
    const { manifest } = await ensure()
    const sizes = await listSizes().catch((e: PackError) => {
      if (e.code === 'PERMISSION_LOST') permissionLost(e, mine)
      throw e
    })
    const listed: (ListedFile & { kind: VerifyFile['kind'] })[] = [
      ...manifest.indexes.map(f => ({ ...f, kind: 'index' as const })),
      ...manifest.packs.map(f => ({ ...f, kind: 'pack' as const })),
    ]
    const bytesTotal = listed.reduce((n, f) => n + f.bytes, 0)
    const files: VerifyFile[] = []
    let bytesDone = 0
    for (const f of listed) {
      onProgress?.({ done: files.length, total: listed.length, bytesDone, bytesTotal, name: f.name })
      let result: VerifyFile['result'] = 'missing'
      let message: string | undefined
      if (sizes.has(f.name)) {
        try {
          const got = await plugin.hashFile({ name: f.name })
          result = got.size !== f.bytes ? 'size_mismatch' : got.sha256 !== f.sha256 ? 'hash_mismatch' : 'ok'
        } catch (e) {
          if (pluginCode(e) === 'NO_PERMISSION') {
            const error = fromPlugin(e, 'IO', { file: f.name })
            permissionLost(error, mine)
            throw error
          }
          if (pluginCode(e) !== 'NOT_FOUND') {
            result = 'error'
            message = pluginMessage(e)
          }
        }
      }
      files.push({ name: f.name, kind: f.kind, result, message })
      bytesDone += f.bytes
    }
    onProgress?.({ done: files.length, total: listed.length, bytesDone, bytesTotal })
    return { ok: files.every(f => f.result === 'ok'), files }
  }

  return {
    getJson, audio, open, reload, pickFolder, verifyAll,
    getStatus: () => status,
    subscribe(listener) {
      listeners.add(listener)
      return () => { listeners.delete(listener) }
    },
  }
}

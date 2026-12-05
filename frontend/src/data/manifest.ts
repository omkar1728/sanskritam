/** Validation of manifest.json and index files (Android/PACK_FORMAT.md; mirrors Android/packfmt.py). */
import { PackError } from './errors'

export const READER_VERSION = 1
export const MANIFEST = 'manifest.json'
const PACK_HEADER_BYTES = 8
const PACK_RE = /^pack-[0-9]{4,}-[0-9a-f]{8}\.slpk$/
const BOOK_RE = /^[a-z0-9][a-z0-9_-]{0,39}$/
const SHA_RE = /^[0-9a-f]{64}$/

export interface ListedFile { name: string; bytes: number; sha256: string }
export interface IndexFile extends ListedFile { book: string }
export interface Manifest {
  format_version: number
  library_id: string
  generation: number
  lead_ms: number
  notices: string[]
  packs: ListedFile[]
  indexes: IndexFile[]
}
export interface Entry { pack: string; off: number; len: number; codec: 'raw' | 'gz'; crc32: number }

type Obj = Record<string, unknown>
const isObj = (v: unknown): v is Obj => typeof v === 'object' && v !== null && !Array.isArray(v)
const isInt = (v: unknown, low = 0): v is number => Number.isSafeInteger(v) && (v as number) >= low
const isSha = (v: unknown) => typeof v === 'string' && SHA_RE.test(v)

export function parseManifest(text: string): Manifest {
  const bad = (why: string): never => {
    throw new PackError('BAD_MANIFEST', `${MANIFEST} is invalid: ${why}`, { file: MANIFEST })
  }
  let m: unknown
  try { m = JSON.parse(text) } catch { bad('not JSON') }
  if (!isObj(m) || m.format !== 'sloka-offline-pack') return bad('not a sloka data library')
  if (!isInt(m.min_reader_version, 1)) bad('min_reader_version')
  // checked before the other fields, so a newer library says "app too old" rather than "corrupt"
  if ((m.min_reader_version as number) > READER_VERSION) {
    throw new PackError('INCOMPATIBLE_VERSION',
      `This data needs a newer app (reader version ${String(m.min_reader_version)}; this app has ${READER_VERSION}).`,
      { file: MANIFEST })
  }
  if (!isInt(m.format_version, 1)) bad('format_version')
  if (typeof m.library_id !== 'string' || !m.library_id) bad('library_id')
  if (!isInt(m.generation, 1)) bad('generation')
  if (!isInt(m.lead_ms)) bad('lead_ms')
  if (!Array.isArray(m.notices) || !m.notices.every(n => typeof n === 'string')) bad('notices')
  const names = new Set<string>()
  const books = new Set<string>()
  for (const field of ['packs', 'indexes'] as const) {
    const list = m[field]
    if (!Array.isArray(list)) return bad(field)
    for (const f of list as unknown[]) {
      if (!isObj(f) || typeof f.name !== 'string') return bad(`${field} item`)
      if (!isInt(f.bytes, 1) || !isSha(f.sha256)) bad(`${f.name}: bytes or sha256`)
      if (field === 'packs') {
        if (!PACK_RE.test(f.name) || (f.bytes as number) < PACK_HEADER_BYTES) bad(`pack ${f.name}`)
      } else {
        if (typeof f.book !== 'string' || !BOOK_RE.test(f.book) || books.has(f.book)) return bad('index book')
        books.add(f.book)
        if (f.name !== `index-${String(m.generation)}-${f.book}.json.gz`) bad(`index name ${f.name}`)
      }
      if (names.has(f.name)) bad(`duplicate name ${f.name}`)
      names.add(f.name)
    }
  }
  return m as unknown as Manifest
}

/** Check one gunzipped index and add its entries to `into`. */
export function addIndex(
  text: string, info: IndexFile, manifest: Manifest, packSizes: Map<string, number>, into: Map<string, Entry>,
): void {
  const bad = (why: string): never => {
    throw new PackError('BAD_INDEX', `${info.name} is invalid: ${why}`, { file: info.name })
  }
  let d: unknown
  try { d = JSON.parse(text) } catch { bad('not JSON') }
  if (!isObj(d) || d.format !== 'sloka-offline-index' || !isObj(d.entries)) return bad('not an index')
  const want: Obj = {
    format_version: 1, library_id: manifest.library_id, generation: manifest.generation, book: info.book,
  }
  for (const [field, value] of Object.entries(want)) {
    if (d[field] !== value) bad(`${field} does not match the manifest`)
  }
  for (const [key, e] of Object.entries(d.entries)) {
    if (!Array.isArray(e) || e.length !== 6) return bad(`entry ${key} is not a 6-element array`)
    const [pack, off, len, codec, crc32, sha] = e as unknown[]
    const size = typeof pack === 'string' ? packSizes.get(pack) : undefined
    if (size === undefined) bad(`entry ${key}: unknown pack`)
    if (!isInt(off, PACK_HEADER_BYTES) || !isInt(len, 1) || off + len > (size as number)) bad(`entry ${key}: range`)
    if ((codec !== 'raw' && codec !== 'gz') || !isInt(crc32) || crc32 > 0xffffffff) bad(`entry ${key}: codec or crc32`)
    if (!isSha(sha)) bad(`entry ${key}: sha256`)
    if (into.has(key)) bad(`key ${key} is in two indexes`)
    into.set(key, { pack, off, len, codec, crc32 } as Entry)
  }
}

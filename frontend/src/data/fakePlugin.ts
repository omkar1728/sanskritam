/// <reference types="node" />
/** Test double of the SlokaData plugin over a real directory (node fs), with the contract's reject codes,
 *  range checks, CRC-32 on the stored bytes and gunzip. Used by tests only. */
import { createHash } from 'node:crypto'
import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { crc32, gunzipSync } from 'node:zlib'
import type { FolderInfo, PluginRejectCode, ReadSliceOptions, SlokaDataPlugin } from './plugin'

export const reject = (code: PluginRejectCode, message: string = code) => Object.assign(new Error(message), { code })

export class FakePlugin implements SlokaDataPlugin {
  dir: string
  folder: FolderInfo = { state: 'ok', name: 'FIXTURE folder' }
  picked: FolderInfo | null = null
  reads: ReadSliceOptions[] = []
  /** Return a code to make that call reject. */
  fail: (method: 'list' | 'readSlice' | 'hashFile', name?: string) => PluginRejectCode | undefined = () => undefined

  constructor(dir: string) { this.dir = dir }

  private check(method: 'list' | 'readSlice' | 'hashFile', name?: string) {
    const code = this.fail(method, name)
    if (code) throw reject(code)
  }

  private bytes(name: string): Buffer {
    const path = join(this.dir, name)
    if (name.includes('/') || !existsSync(path)) throw reject('NOT_FOUND', `no file ${name}`)
    return readFileSync(path)
  }

  async getFolder() { return this.folder }

  async pickFolder() {
    if (this.picked) this.folder = this.picked
    return this.folder
  }

  async list() {
    this.check('list')
    return { files: readdirSync(this.dir).map(name => ({ name, size: statSync(join(this.dir, name)).size })) }
  }

  async readSlice(o: ReadSliceOptions) {
    this.reads.push(o)
    this.check('readSlice', o.name)
    const file = this.bytes(o.name)
    if (o.offset < 0 || o.length < 0 || o.offset + o.length > file.length) throw reject('BAD_RANGE')
    let data: Buffer = file.subarray(o.offset, o.offset + o.length)
    if (o.crc32 !== undefined && crc32(data) !== o.crc32) throw reject('CRC_MISMATCH')
    if (o.gzip) {
      try { data = gunzipSync(data) } catch { throw reject('IO', 'gzip') }
    }
    if (!(o.gzip || o.text)) return { data: data.toString('base64') }
    try { return { data: new TextDecoder('utf-8', { fatal: true }).decode(data) } } catch { throw reject('IO', 'utf-8') }
  }

  async hashFile({ name }: { name: string }) {
    this.check('hashFile', name)
    const file = this.bytes(name)
    return { sha256: createHash('sha256').update(file).digest('hex'), size: file.length }
  }
}

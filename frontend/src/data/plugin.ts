/** Typed wrapper of the native `SlokaData` plugin (contract: Android/PLAN_offline_packs.md, PACK_FORMAT.md). */
import { registerPlugin } from '@capacitor/core'

export type FolderState = 'none' | 'ok' | 'lost' | 'unsupported'
export interface FolderInfo { state: FolderState; name?: string }

export interface ReadSliceOptions {
  name: string
  offset: number
  length: number
  /** Unsigned CRC-32 of the stored bytes, checked before gunzip. May be 0. */
  crc32?: number
  gzip?: boolean
  text?: boolean
}

export interface SlokaDataPlugin {
  /** After a cancel, resolves with the unchanged current state. */
  pickFolder(): Promise<FolderInfo>
  getFolder(): Promise<FolderInfo>
  list(): Promise<{ files: { name: string; size: number }[] }>
  /** `data` is a UTF-8 string if `gzip` or `text` is true, otherwise padded base64. */
  readSlice(options: ReadSliceOptions): Promise<{ data: string }>
  hashFile(options: { name: string }): Promise<{ sha256: string; size: number }>
}

/** `code` of a rejected plugin call. */
export type PluginRejectCode =
  | 'NOT_FOUND' | 'SHORT_READ' | 'CRC_MISMATCH' | 'NO_PERMISSION' | 'UNSUPPORTED' | 'BAD_RANGE' | 'IO'

export const SlokaData = registerPlugin<SlokaDataPlugin>('SlokaData')

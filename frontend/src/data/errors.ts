export type PackErrorCode =
  // the whole library is unusable: show the setup screen (see isSetupError)
  | 'NO_FOLDER' | 'PERMISSION_LOST' | 'UNSUPPORTED_PROVIDER' | 'NO_MANIFEST' | 'BAD_MANIFEST'
  | 'INCOMPATIBLE_VERSION' | 'BAD_INDEX'
  // one request failed
  | 'PACK_MISSING' | 'PACK_TRUNCATED' | 'PACK_CORRUPT' | 'NOT_IN_DATA' | 'IO'

const SETUP: ReadonlySet<PackErrorCode> = new Set<PackErrorCode>([
  'NO_FOLDER', 'PERMISSION_LOST', 'UNSUPPORTED_PROVIDER', 'NO_MANIFEST', 'BAD_MANIFEST', 'INCOMPATIBLE_VERSION',
  'BAD_INDEX',
])

export class PackError extends Error {
  readonly code: PackErrorCode
  /** File in the data folder that the error is about, if any. */
  readonly file?: string
  /** Logical key that was requested, if any. */
  readonly key?: string

  constructor(code: PackErrorCode, message: string, where: { file?: string; key?: string } = {}) {
    super(message)
    this.name = 'PackError'
    this.code = code
    this.file = where.file
    this.key = where.key
  }
}

/** True for errors that the setup screen (choose folder / reload) has to deal with. UNSUPPORTED_PROVIDER can
 *  also come from a single read of a folder that does not give seekable files. */
export const isSetupError = (e: unknown): e is PackError => e instanceof PackError && SETUP.has(e.code)

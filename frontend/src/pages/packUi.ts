import type { PackErrorCode } from '../data/errors'
import type { PackStatus, VerifyFile } from '../data/pack'

/** What the app shows for a data page: the page, a waiting note, or the data folder screen. */
export function packGate(status: PackStatus): 'page' | 'wait' | 'setup' {
  return status.state === 'ready' ? 'page' : status.state === 'error' ? 'setup' : 'wait'
}

const COPY = 'Copy the data folder from the computer to Documents/SlokaData on this phone over USB'
const RECOPY = `${COPY} again (packs and indexes first, manifest.json last), then press Reload.`

export const PACK_ERRORS: Record<PackErrorCode, { title: string; help: string }> = {
  NO_FOLDER: {
    title: 'No data folder chosen',
    help: `${COPY}, then press "Choose folder" and select it.`,
  },
  PERMISSION_LOST: {
    title: 'Access to the data folder was lost',
    help: 'Press "Choose folder" and select the data folder (Documents/SlokaData) again. If it was moved or deleted, copy it from the computer over USB first.',
  },
  UNSUPPORTED_PROVIDER: {
    title: 'This storage location is not supported',
    help: 'Choose a folder in the phone\'s own storage, such as Documents/SlokaData. Cloud drives and similar locations do not work.',
  },
  NO_MANIFEST: {
    title: 'This folder holds no data',
    help: `There is no manifest.json in it. Choose the folder that directly contains manifest.json. ${COPY} if it is not there yet.`,
  },
  BAD_MANIFEST: { title: 'The data list (manifest.json) is damaged', help: RECOPY },
  INCOMPATIBLE_VERSION: {
    title: 'The data is newer than this app',
    help: 'Install a newer version of the app, or choose a folder with data made for this version.',
  },
  BAD_INDEX: { title: 'An index file is missing or damaged', help: RECOPY },
  PACK_MISSING: { title: 'A data file is missing', help: RECOPY },
  PACK_TRUNCATED: { title: 'A data file is incomplete', help: RECOPY },
  PACK_CORRUPT: { title: 'A data file is damaged', help: `Run "Verify data" to find it. ${RECOPY}` },
  NOT_IN_DATA: {
    title: 'This item is not in the data',
    help: 'The chosen data does not include it. Copy newer data if you expected it to be there.',
  },
  IO: {
    title: 'The data could not be read',
    help: 'Press Reload. If it fails again, choose the folder again or copy the data from the computer over USB again.',
  },
}

export const BAD_PACK_LABEL = { missing: 'missing', truncated: 'incomplete', wrong_size: 'wrong size' } as const

export const VERIFY_LABEL: Record<VerifyFile['result'], string> = {
  ok: 'OK', missing: 'Missing', size_mismatch: 'Wrong size', hash_mismatch: 'Content differs (damaged)',
  error: 'Could not be read',
}

export function formatBytes(n: number): string {
  if (n < 1024) return `${n} B`
  const units = ['KiB', 'MiB', 'GiB']
  let x = n / 1024, i = 0
  while (x >= 1024 && i < units.length - 1) { x /= 1024; i++ }
  return `${x.toFixed(1)} ${units[i]}`
}

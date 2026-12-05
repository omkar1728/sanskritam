import { useSyncExternalStore } from 'react'
import type { PackSource, PackStatus } from '../data/pack'

const CLOSED: PackStatus = { state: 'closed' }
const noSubscribe = () => () => {}
const closed = () => CLOSED

/** The pack library's status; 'closed' for ever when there is no pack source. */
export function usePackStatus(source: PackSource | null): PackStatus {
  return useSyncExternalStore(source?.subscribe ?? noSubscribe, source?.getStatus ?? closed)
}

import type { AudioHandle } from './source'

interface Slot { url: string; refs: number; stale: boolean }
interface Pending { waiters: number; promise: Promise<Slot> }

/** Small LRU of Blob URLs with reference counts. A URL is revoked only when nobody holds it: on eviction, or on
 *  the last release after clear(). URLs in use are never evicted, so the cache can briefly exceed `capacity`. */
export class AudioCache {
  private slots = new Map<number, Slot>() // oldest first
  private pending = new Map<number, Pending>()
  private epoch = 0
  private capacity: number
  private revoke: (url: string) => void

  constructor(capacity: number, revoke: (url: string) => void) {
    this.capacity = capacity
    this.revoke = revoke
  }

  async get(id: number, load: () => Promise<string>): Promise<AudioHandle> {
    const hit = this.slots.get(id)
    if (hit) {
      this.slots.delete(id)
      this.slots.set(id, hit)
      hit.refs++
      return this.handle(id, hit)
    }
    let p = this.pending.get(id)
    if (p) {
      p.waiters++
    } else {
      const epoch = this.epoch
      const created: Pending = { waiters: 1, promise: undefined as unknown as Promise<Slot> }
      created.promise = load().then(
        url => {
          // refs are counted here, before any trim, so no waiter's URL can be evicted under it
          const slot = { url, refs: created.waiters, stale: epoch !== this.epoch }
          if (!slot.stale) {
            this.pending.delete(id)
            this.slots.set(id, slot)
            this.trim()
          }
          return slot
        },
        e => {
          if (epoch === this.epoch) this.pending.delete(id)
          throw e
        },
      )
      this.pending.set(id, created)
      p = created
    }
    return this.handle(id, await p.promise)
  }

  /** Forget everything (the library changed). */
  clear(): void {
    this.epoch++
    this.pending.clear()
    for (const slot of this.slots.values()) {
      slot.stale = true
      if (slot.refs === 0) this.revoke(slot.url)
    }
    this.slots.clear()
  }

  private handle(id: number, slot: Slot): AudioHandle {
    let released = false
    return {
      url: slot.url,
      release: () => {
        if (released) return
        released = true
        slot.refs--
        if (slot.refs > 0) return
        if (slot.stale || this.slots.get(id) !== slot) this.revoke(slot.url)
        else this.trim()
      },
    }
  }

  private trim(): void {
    for (const [id, slot] of this.slots) {
      if (this.slots.size <= this.capacity) return
      if (slot.refs === 0) {
        this.slots.delete(id)
        this.revoke(slot.url)
      }
    }
  }
}

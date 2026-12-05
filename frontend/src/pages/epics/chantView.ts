import type { AudioRef, ChantMap } from '../../types'

/** Audio of one epic verse. undefined: the chant map is not loaded, so say nothing about audio. */
export function verseAudio(chants: ChantMap | null, epic: string, verseId: string): AudioRef[] | undefined {
  if (!chants) return undefined
  const key = `${epic}-${verseId}`
  return Object.prototype.hasOwnProperty.call(chants, key) ? chants[key] : []
}

/** At most one player is open: tapping the open verse closes it, tapping another one moves it there. */
export function nextOpen(
  current: { page: string; verse: string } | null, page: string, verse: string,
): { page: string; verse: string } | null {
  return current?.page === page && current.verse === verse ? null : { page, verse }
}

/** The verse card hides its own text only while its open player is ready and shows the text itself. */
export const textHidden = (open: boolean, ready: boolean) => open && ready

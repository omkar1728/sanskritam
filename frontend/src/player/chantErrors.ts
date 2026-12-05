import { PackError } from '../data/errors'

/** An error as shown to the user; always names the data file if the error is about one. */
export function errorText(e: unknown): string {
  const message = e instanceof Error ? e.message : String(e)
  return e instanceof PackError && e.file && !message.includes(e.file) ? `${message} (file: ${e.file})` : message
}

/** What to say when the alignment could not be loaded. null: it simply does not exist (or the backend has none),
 *  which the plain player already explains. A damaged or missing data file is reported. */
export function alignmentProblem(e: unknown): string | null {
  return e instanceof PackError && e.code !== 'NOT_IN_DATA' ? errorText(e) : null
}

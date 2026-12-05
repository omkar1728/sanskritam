/** Where the app's read-only data comes from: the backend ('web'), static files bundled in the APK
 *  ('bundled', legacy) or the offline pack folder on the phone ('pack'). */

export interface AudioHandle {
  /** URL for an <audio> element. Valid until release() is called. */
  url: string
  /** Call exactly when the URL is no longer used (unmount, change of item). Calling it again does nothing. */
  release(): void
}

export interface DataSource {
  /** `path` is the GET API path, '/api/...' (percent-encoded segments and a query string are allowed). */
  getJson<T = unknown>(path: string): Promise<T>
  audio(jobId: number): Promise<AudioHandle>
}

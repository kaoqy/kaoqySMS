/** HTTP Retry-After accepts either delay-seconds or an HTTP-date. */
export function readRetryAfter(value: unknown, now = Date.now()): number | null {
  if (typeof value !== 'string' && typeof value !== 'number') return null
  const text = String(value).trim()
  if (/^\d+$/.test(text)) {
    const seconds = Number(text)
    return Number.isSafeInteger(seconds) ? Math.max(1, seconds) : null
  }
  // Don't let Date.parse coerce malformed numeric delays (e.g. -1) to dates.
  if (!/^[a-z]{3},/i.test(text)) return null
  const when = Date.parse(text)
  return Number.isFinite(when) ? Math.max(1, Math.ceil((when - now) / 1000)) : null
}

/** Persist an absolute cooldown; delayed timers and route changes cannot shorten it. */
export function refreshDeadline(previous: number, delay: number, now: number): number {
  if (!Number.isFinite(delay) || delay <= 0) return previous
  return Math.max(previous, now + Math.ceil(delay) * 1000)
}

export function cooldownSeconds(deadline: number, now: number): number {
  return Math.max(0, Math.ceil((deadline - now) / 1000))
}

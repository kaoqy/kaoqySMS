import { expiryTimestamp, secondsBeforeExpiry } from './expiry'

type Source = 'local' | 'upstream'

function toDate(iso: string | null, source: Source = 'local'): Date | null {
  if (!iso) return null
  const parsed = source === 'upstream' ? expiryTimestamp(iso) : Date.parse(iso.replace(' ', 'T'))
  return parsed === null || !Number.isFinite(parsed) ? null : new Date(parsed)
}

const pad = (n: number): string => String(n).padStart(2, '0')

/** 07-14 18:22 */
export function shortTime(iso: string | null, source?: Source): string {
  const d = toDate(iso, source)
  if (!d) return '--'
  return `${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

/** 2026/07/14 18:22:31 */
export function fullTime(iso: string | null, source?: Source): string {
  const d = toDate(iso, source)
  if (!d) return '--'
  return `${d.getFullYear()}/${pad(d.getMonth() + 1)}/${pad(d.getDate())} ${pad(d.getHours())}:${pad(
    d.getMinutes(),
  )}:${pad(d.getSeconds())}`
}

/** 2026-07-14 18:22 */
export function dateTime(iso: string | null, source?: Source): string {
  const d = toDate(iso, source)
  if (!d) return '—'
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`
}

/** 18:22:31 */
export function clockTime(iso: string | null): string {
  const d = toDate(iso)
  if (!d) return '--:--'
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}

/** 刚刚 / 3 分钟前 / 5 小时前 / 2 天前 / 07-14 */
export function relativeTime(iso: string | null): string {
  const d = toDate(iso)
  if (!d) return '--'
  const diff = Date.now() - d.getTime()
  if (diff < 0) {
    const ahead = -diff
    if (ahead < 60_000) return '即将'
    if (ahead < 3_600_000) return `${Math.floor(ahead / 60_000)} 分钟后`
    if (ahead < 86_400_000) return `${Math.floor(ahead / 3_600_000)} 小时后`
    return `${Math.floor(ahead / 86_400_000)} 天后`
  }
  if (diff < 45_000) return '刚刚'
  if (diff < 3_600_000) return `${Math.max(1, Math.floor(diff / 60_000))} 分钟前`
  if (diff < 86_400_000) return `${Math.floor(diff / 3_600_000)} 小时前`
  if (diff < 7 * 86_400_000) return `${Math.floor(diff / 86_400_000)} 天前`
  return `${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

/** 2026-07-14 */
export function dayKey(iso: string | null): string {
  const d = toDate(iso)
  if (!d) return '未知日期'
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

/** 今天 / 昨天 / 2026年07月14日 */
export function dayLabel(iso: string | null): string {
  const d = toDate(iso)
  if (!d) return '未知日期'
  const today = new Date()
  const startOf = (x: Date): number =>
    new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime()
  const diffDays = Math.round((startOf(today) - startOf(d)) / 86_400_000)
  if (diffDays === 0) return '今天'
  if (diffDays === 1) return '昨天'
  return `${d.getFullYear()}年${pad(d.getMonth() + 1)}月${pad(d.getDate())}日`
}

/** 距离目标时间还剩多少秒（已过期返回 0） */
export function remainingSeconds(iso: string | null): number {
  return secondsBeforeExpiry(iso, Date.now()) ?? 0
}

/** 02:31 */
export function mmss(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds))
  return `${pad(Math.floor(s / 60))}:${pad(s % 60)}`
}

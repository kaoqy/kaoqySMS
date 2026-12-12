const DAY = 86_400_000
const HOUR = 3_600_000
const MINUTE = 60_000

// v0.1.3 sends offsets. Naked timestamps from v0.1.2 are upstream Shanghai time,
// never web browser local time. This parser is for service/payment expiry only.
export function expiryTimestamp(value: string | null | undefined): number | null {
  if (!value) return null
  const match = /^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?)(Z|[+-]\d{2}:?\d{2})?$/i.exec(value.trim())
  if (!match) return null
  const [, date, clock, zone = '+08:00'] = match
  const day = Date.parse(`${date}T00:00:00Z`)
  if (!Number.isFinite(day) || new Date(day).toISOString().slice(0, 10) !== date) return null
  const time = Date.parse(`${date}T${clock}${zone}`)
  return Number.isFinite(time) ? time : null
}

export function secondsBeforeExpiry(value: string | null, now: number): number | null {
  const target = expiryTimestamp(value)
  return target === null ? null : Math.max(0, Math.ceil((target - now) / 1000))
}

export function numberValidity(ms: number | null, days?: number | null, expired = false, soon = false) {
  if (expired || (ms !== null && ms <= 0) || (ms === null && days != null && days < 0)) {
    return { tone: 'bad', text: '已过期' } as const
  }
  if (ms === null) {
    if (days == null || !Number.isFinite(days)) return { tone: 'mute', text: '到期时间未知' } as const
    if (days === 0) return { tone: 'warn', text: '剩余不足 1 天' } as const
    return { tone: soon || days <= 7 ? 'warn' : 'ok', text: `剩余 ${days} 天` } as const
  }
  const tone = ms <= 7 * DAY ? 'warn' : 'ok'
  if (ms < MINUTE) return { tone, text: '剩余不足 1 分钟' }
  if (ms < HOUR) return { tone, text: `剩余 ${Math.floor(ms / MINUTE)} 分钟` }
  if (ms < DAY) {
    const minutes = Math.floor((ms % HOUR) / MINUTE)
    return { tone, text: `剩余 ${Math.floor(ms / HOUR)} 小时${minutes ? ` ${minutes} 分` : ''}` }
  }
  const hours = Math.floor((ms % DAY) / HOUR)
  return { tone, text: `剩余 ${Math.floor(ms / DAY)} 天${ms <= 7 * DAY && hours ? ` ${hours} 小时` : ''}` }
}

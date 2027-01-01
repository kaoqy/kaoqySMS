// 短信收件箱本地筛选纯逻辑：按发送方/正文/验证码匹配，不发请求。
export interface SmsLike { sender?: string | null; content?: string | null; code?: string | null }

export function normalizeSmsQuery(query: string): string {
  return query.trim().toLocaleLowerCase()
}

export function smsMatches(item: SmsLike, query: string): boolean {
  const q = normalizeSmsQuery(query)
  if (!q) return true
  return [item.sender, item.content, item.code]
    .some(value => (value ?? '').toLocaleLowerCase().includes(q))
}

export function filterSms<T extends SmsLike>(items: readonly T[], query: string): T[] {
  if (!normalizeSmsQuery(query)) return [...items]
  return items.filter(item => smsMatches(item, query))
}

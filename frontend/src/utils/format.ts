const SYMBOLS: Record<string, string> = {
  CNY: '¥',
  RMB: '¥',
  CAD: 'C$',
  USD: '$',
  AUD: 'A$',
  HKD: 'HK$',
  EUR: '€',
  GBP: '£',
  JPY: '¥',
}

/** 金额展示：优先渠道币种，缺省回落到订单币种 */
export function formatAmount(amount: number | null, currency: string | null): string {
  if (amount === null || amount === undefined) return '--'
  const code = (currency ?? '').toUpperCase()
  const symbol = SYMBOLS[code]
  const num = Number.isInteger(amount) ? String(amount) : amount.toFixed(2)
  if (symbol) return `${symbol}${num}`
  return code ? `${num} ${code}` : num
}

/**
 * 号码展示：NANP（CA/US）为 +1 (613) 490-7519，保留脱敏尾号；
 * 澳大利亚（+61）不套 NANP：手机 +61 412 345 678、固话 +61 2 1234 5678。
 */
export function formatPhone(phone: string, display = ''): string {
  const value = phone.trim() || display.trim()
  const compact = value.replace(/[+()（）.\s-]/g, '')
  const nanp = /^1(\d{3})(\d{3})(\d{4}|\*{4})$/.exec(compact)
  if (nanp) return `+1 (${nanp[1]}) ${nanp[2]}-${nanp[3]}`
  const auMobile = /^61(4\d{2})(\d{3})(\d{3}|\*{3,4})$/.exec(compact)
  if (auMobile) return `+61 ${auMobile[1]} ${auMobile[2]} ${auMobile[3]}`
  const auLandline = /^61([2378])(\d{4})(\d{4}|\*{4})$/.exec(compact)
  if (auLandline) return `+61 ${auLandline[1]} ${auLandline[2]} ${auLandline[3]}`
  const cnMobile = /^(86)(1\d{2})(\d{4})(\d{4})$/.exec(compact)
  if (cnMobile) return `+${cnMobile.slice(1).join(' ')}`
  return display.trim() || (/^\d{7,15}$/.test(value) ? `+${value}` : value)
}

export function formatInt(n: number | null | undefined): string {
  if (n === null || n === undefined) return '--'
  return new Intl.NumberFormat('zh-CN').format(n)
}

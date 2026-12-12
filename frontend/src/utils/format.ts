const SYMBOLS: Record<string, string> = {
  CNY: '¥',
  RMB: '¥',
  CAD: 'C$',
  USD: '$',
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

export function formatInt(n: number | null | undefined): string {
  if (n === null || n === undefined) return '--'
  return new Intl.NumberFormat('zh-CN').format(n)
}

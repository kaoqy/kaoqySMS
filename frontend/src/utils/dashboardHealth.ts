/**
 * 仪表盘健康度纯逻辑：占比、告警判定、健康分。
 * 无框架依赖，runtime 测试（tests/dashboard.test.cjs）直接加载。
 * 输入字段全部可选：后端缺字段 / 旧版本返回时按「未知」处理，不误报。
 */

export interface DashboardStatsLike {
  accounts?: number
  accounts_active?: number
  accounts_need_relogin?: number
  accounts_banned?: number
  numbers?: number
  numbers_active?: number
  numbers_public?: number
  numbers_expiring_7d?: number
  renewals_needed?: number
  orders?: number
  orders_paid?: number
  pay_success_rate?: number
}

function finite(value: number | undefined | null): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

/** part/total，钳制到 [0,1]；分母缺失/≤0 或分子缺失时返回 null（未知，不画 0%）。 */
export function ratio(part: number | undefined | null, total: number | undefined | null): number | null {
  const p = finite(part)
  const t = finite(total)
  if (p === null || t === null || t <= 0) return null
  return Math.min(1, Math.max(0, p / t))
}

/** 已是 0..1 的比率（如 pay_success_rate）钳制；缺失/非数返回 null。 */
export function clampRate(rate: number | undefined | null): number | null {
  const r = finite(rate)
  return r === null ? null : Math.min(1, Math.max(0, r))
}

export function percentText(value: number | null): string {
  return value === null ? '—' : `${Math.round(value * 100)}%`
}

export interface HealthAlert {
  key: 'need_relogin' | 'banned' | 'expiring' | 'renewals'
  label: string
  count: number
  to: string
  level: 'warn' | 'bad'
}

/**
 * 健康告警：任一计数 >0 才出现；缺字段视为 0（不误报）。
 * 跳转参数与各管理页 useQueryFilters 的 query 名一致。
 */
export function healthAlerts(stats: DashboardStatsLike | null | undefined): HealthAlert[] {
  if (!stats) return []
  const alerts: HealthAlert[] = []
  const push = (key: HealthAlert['key'], label: string, count: number | undefined, to: string, level: HealthAlert['level']) => {
    const n = finite(count)
    if (n !== null && n > 0) alerts.push({ key, label, count: n, to, level })
  }
  push('need_relogin', '个账号待重登', stats.accounts_need_relogin, '/admin/accounts?status=need_relogin', 'warn')
  push('banned', '个账号已封禁', stats.accounts_banned, '/admin/accounts?status=banned', 'bad')
  push('expiring', '个号码 7 天内到期', stats.numbers_expiring_7d, '/admin/numbers?status=active', 'warn')
  push('renewals', '个号码待真实续费', stats.renewals_needed, '/admin/numbers?renewal=1', 'warn')
  return alerts
}

export interface RatioBar {
  key: 'accounts' | 'numbers_active' | 'numbers_public' | 'pay'
  label: string
  /** 0..1；null 表示暂无数据（分母为 0/缺字段） */
  value: number | null
  detail: string
  to: string
}

export function ratioBars(stats: DashboardStatsLike | null | undefined): RatioBar[] {
  const s = stats ?? {}
  const pay = (finite(s.orders) ?? 0) > 0
    ? clampRate(s.pay_success_rate) ?? ratio(s.orders_paid, s.orders)
    : null
  return [
    {
      key: 'accounts', label: '账号健康', value: ratio(s.accounts_active, s.accounts),
      detail: `正常 ${s.accounts_active ?? '—'} / 共 ${s.accounts ?? '—'} 个账号`,
      to: '/admin/accounts?status=active',
    },
    {
      key: 'numbers_active', label: '号码生效', value: ratio(s.numbers_active, s.numbers),
      detail: `生效 ${s.numbers_active ?? '—'} / 共 ${s.numbers ?? '—'} 个号码`,
      to: '/admin/numbers?status=active',
    },
    {
      key: 'numbers_public', label: '公开占比', value: ratio(s.numbers_public, s.numbers_active),
      detail: `已公开 ${s.numbers_public ?? '—'} / 生效 ${s.numbers_active ?? '—'} 个号码`,
      to: '/admin/numbers?public=1',
    },
    {
      key: 'pay', label: '支付成功率', value: pay,
      detail: (finite(s.orders) ?? 0) > 0 ? `已支付 ${s.orders_paid ?? '—'} / 共 ${s.orders} 笔订单` : '尚无订单',
      to: '/admin/orders?status=paid',
    },
  ]
}

/**
 * 健康分 0..100：账号健康 40 + 号码生效 30 + 支付成功率 30，
 * 缺失分量（分母 0/无订单）不计入并按剩余权重归一；全缺失返回 null。
 */
export function healthScore(stats: DashboardStatsLike | null | undefined): number | null {
  if (!stats) return null
  const parts: { value: number; weight: number }[] = []
  const accounts = ratio(stats.accounts_active, stats.accounts)
  if (accounts !== null) parts.push({ value: accounts, weight: 40 })
  const numbers = ratio(stats.numbers_active, stats.numbers)
  if (numbers !== null) parts.push({ value: numbers, weight: 30 })
  if ((finite(stats.orders) ?? 0) > 0) {
    const pay = clampRate(stats.pay_success_rate) ?? ratio(stats.orders_paid, stats.orders)
    if (pay !== null) parts.push({ value: pay, weight: 30 })
  }
  if (!parts.length) return null
  const totalWeight = parts.reduce((sum, p) => sum + p.weight, 0)
  return Math.round((parts.reduce((sum, p) => sum + p.value * p.weight, 0) / totalWeight) * 100)
}

export function healthGrade(score: number | null): string | null {
  if (score === null) return null
  if (score >= 90) return '优良'
  if (score >= 70) return '注意'
  return '需处理'
}

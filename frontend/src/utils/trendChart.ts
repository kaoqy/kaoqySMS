/**
 * 仪表盘趋势图纯几何逻辑（无框架依赖，runtime 测试直接加载）。
 * 柱状（短信）+ 折线（已支付订单）共用同一纵轴，避免双轴误读；
 * 所有坐标在 viewBox 空间内计算，组件只负责渲染 SVG。
 */

export interface TrendPoint {
  day: string
  sms: number
  ordersPaid: number
  siteUsers: number
  redemptions: number
}

export interface TrendSeriesInput {
  days?: string[]
  sms?: number[]
  orders_paid?: number[]
  site_users?: number[]
  redemptions?: number[]
}

function clean(values: number[] | undefined, length: number): number[] {
  return Array.from({ length }, (_, i) => {
    const v = Number(values?.[i])
    return Number.isFinite(v) && v > 0 ? Math.floor(v) : 0
  })
}

/** 把后端 trend_14d 归一化为等长点列；缺失/畸形数据降级为空数组。 */
export function normalizeTrend(input: TrendSeriesInput | null | undefined): TrendPoint[] {
  const days = Array.isArray(input?.days) ? input.days.filter((d) => typeof d === 'string') : []
  if (!days.length) return []
  const sms = clean(input?.sms, days.length)
  const orders = clean(input?.orders_paid, days.length)
  const users = clean(input?.site_users, days.length)
  const redemptions = clean(input?.redemptions, days.length)
  return days.map((day, i) => ({
    day,
    sms: sms[i],
    ordersPaid: orders[i],
    siteUsers: users[i],
    redemptions: redemptions[i],
  }))
}

export function trendTotals(points: TrendPoint[]): { sms: number; ordersPaid: number; siteUsers: number; redemptions: number; peakSms: number } {
  return {
    sms: points.reduce((sum, p) => sum + p.sms, 0),
    ordersPaid: points.reduce((sum, p) => sum + p.ordersPaid, 0),
    siteUsers: points.reduce((sum, p) => sum + p.siteUsers, 0),
    redemptions: points.reduce((sum, p) => sum + p.redemptions, 0),
    peakSms: points.reduce((max, p) => Math.max(max, p.sms), 0),
  }
}

/** 纵轴上限：向上取整到「好看」的刻度（1/2/5×10^n），全零时给 4 避免除零。 */
export function niceCeil(max: number): number {
  if (!Number.isFinite(max) || max <= 0) return 4
  const pow = 10 ** Math.floor(Math.log10(max))
  for (const step of [1, 2, 2.5, 5, 10]) {
    if (max <= step * pow) return step * pow
  }
  return 10 * pow
}

export interface ChartGeometry {
  width: number
  height: number
  padLeft: number
  padRight: number
  padTop: number
  padBottom: number
  ceil: number
  ticks: number[]
  bars: { x: number; y: number; w: number; h: number; day: string; value: number }[]
  linePoints: string
  dots: { cx: number; cy: number; day: string; value: number }[]
  /** 需要展示的横轴标签下标（首/中/尾附近，避免 14 个标签挤在一起）。 */
  labelIndexes: number[]
}

export function chartGeometry(
  points: TrendPoint[],
  width = 720,
  height = 220,
): ChartGeometry {
  const padLeft = 34
  const padRight = 10
  const padTop = 12
  const padBottom = 24
  const innerW = Math.max(0, width - padLeft - padRight)
  const innerH = Math.max(0, height - padTop - padBottom)
  const max = points.reduce((m, p) => Math.max(m, p.sms, p.ordersPaid), 0)
  const ceil = niceCeil(max)
  const ticks = [0, ceil / 2, ceil]
  const slot = points.length ? innerW / points.length : innerW
  const barW = Math.min(26, Math.max(4, slot * 0.58))
  const yFor = (v: number) => padTop + innerH - (innerH * v) / ceil
  const bars = points.map((p, i) => {
    const cx = padLeft + slot * i + slot / 2
    const y = yFor(p.sms)
    return { x: cx - barW / 2, y, w: barW, h: Math.max(0, padTop + innerH - y), day: p.day, value: p.sms }
  })
  const dots = points.map((p, i) => ({
    cx: padLeft + slot * i + slot / 2,
    cy: yFor(p.ordersPaid),
    day: p.day,
    value: p.ordersPaid,
  }))
  const labelIndexes = points.length <= 7
    ? points.map((_, i) => i)
    : [0, Math.floor((points.length - 1) / 3), Math.floor(((points.length - 1) * 2) / 3), points.length - 1]
  return {
    width, height, padLeft, padRight, padTop, padBottom, ceil, ticks, bars,
    linePoints: dots.map((d) => `${d.cx.toFixed(1)},${d.cy.toFixed(1)}`).join(' '),
    dots, labelIndexes,
  }
}

/** 横轴短标签：2027-01-01 → 1/1。 */
export function shortDay(day: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(day)
  return m ? `${Number(m[2])}/${Number(m[3])}` : day
}

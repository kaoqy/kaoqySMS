/**
 * Dial（getdial.ai）前端纯逻辑（无框架依赖，tests/dial.test.cjs 直接加载）：
 * guided 注册状态机映射、表单校验、发短信配额、真实到期倒计时、
 * 认领套餐/伪支付识别。契约见 docs/PROVIDERS.md「Dial 插件」。
 * 注意：code/coupon/API Key 只在内存表单中流转，绝不写入 localStorage。
 */

export const DIAL_PROVIDER_ID = 'dial'

export function isDialProvider(provider: string | null | undefined): boolean {
  return (provider ?? '').trim() === DIAL_PROVIDER_ID
}

/* ---------------- guided 注册状态机 ---------------- */

/** 向导步：coupon=邮箱(+coupon) / verify_email / register_number / verify_number / done */
export type DialGuidedStep =
  | 'coupon' | 'verify_email' | 'register_number' | 'verify_number' | 'done'

export const DIAL_GUIDED_STEPS: readonly { key: DialGuidedStep; label: string }[] = [
  { key: 'coupon', label: '邮箱' },
  { key: 'verify_email', label: '邮箱验证码' },
  { key: 'register_number', label: '绑定手机号' },
  { key: 'verify_number', label: '短信验证码' },
  { key: 'done', label: '完成' },
]

export const DIAL_PENDING_STATES: readonly string[] = [
  'dial_pending_coupon',
  'dial_awaiting_email_code',
  'dial_awaiting_phone',
  'dial_awaiting_sms_code',
]

export function isDialPending(
  account: { provider?: string | null; register_state?: string | null } | null | undefined,
): boolean {
  return !!account && isDialProvider(account.provider)
    && DIAL_PENDING_STATES.includes(account.register_state ?? '')
}

/** pending 账号续跑应跳到的向导步；非 pending 返回 null。 */
export function dialStepForRegisterState(state: string | null | undefined): DialGuidedStep | null {
  switch (state) {
    case 'dial_pending_coupon': return 'coupon'
    case 'dial_awaiting_email_code': return 'verify_email'
    case 'dial_awaiting_phone': return 'register_number'
    case 'dial_awaiting_sms_code': return 'verify_number'
    default: return null
  }
}

/**
 * 后端 guided 响应 next_step → 向导步；next_step 缺失/未知时回落
 * register_state 推导，两者都没有则停留在当前步（不乱跳）。
 */
export function dialNextStep(
  result: { next_step?: string | null; register_state?: string | null },
  current: DialGuidedStep,
): DialGuidedStep {
  const next = (result.next_step ?? '').trim()
  if (next === 'coupon' || next === 'verify_email' || next === 'register_number'
    || next === 'verify_number' || next === 'done') return next
  if (result.register_state === 'logged_in') return 'done'
  return dialStepForRegisterState(result.register_state) ?? current
}

/** pending 进度 x/4（coupon 步为 1）；非 pending 返回 0。 */
export function dialRegisterProgress(state: string | null | undefined): number {
  const step = dialStepForRegisterState(state)
  if (!step) return 0
  return DIAL_GUIDED_STEPS.findIndex((entry) => entry.key === step) + 1
}

/* ---------------- guided 表单校验（与后端对齐） ---------------- */

export function validateGuidedEmail(email: string): string {
  const value = email.trim()
  if (!value) return '请填写邮箱。'
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value)) return '邮箱格式不正确。'
  return ''
}

export function validateGuidedCode(code: string, label = '验证码'): string {
  const value = code.trim()
  if (!value) return `请填写${label}。`
  if (value.length > 32) return `${label}过长，请确认后重试。`
  return ''
}

/** 归一化为 E.164：去空格/横线/括号；无 + 前缀视为不合法（后端同样拒绝）。 */
export function normalizeE164(raw: string): string {
  return raw.trim().replace(/[\s\-()]/g, '')
}

export function validateE164(raw: string): string {
  const value = normalizeE164(raw)
  if (!value) return '请填写要绑定的手机号。'
  if (!/^\+[1-9]\d{6,14}$/.test(value)) {
    return '手机号需为 E.164 格式（如 +8613800138000，含国家码）。'
  }
  return ''
}

/** start 载荷：coupon 为空时省略，避免覆盖后端已存 coupon。 */
export function buildDialStartPayload(email: string, coupon: string): Record<string, string> {
  const payload: Record<string, string> = { email: email.trim() }
  if (coupon.trim()) payload.coupon = coupon.trim()
  return payload
}

/* ---------------- 发短信配额 ---------------- */

export interface SmsSendQuota {
  used: number
  limit: number
  remaining: number
}

/** 归一化后端 sms_send_quota；缺失/畸形返回 null（非 Dial 号码即如此）。 */
export function normalizeQuota(value: unknown): SmsSendQuota | null {
  if (!value || typeof value !== 'object') return null
  const raw = value as Record<string, unknown>
  const used = Number(raw.used)
  const limit = Number(raw.limit)
  if (!Number.isFinite(used) || !Number.isFinite(limit) || limit <= 0) return null
  const remainingRaw = Number(raw.remaining)
  const remaining = Number.isFinite(remainingRaw)
    ? Math.max(0, remainingRaw)
    : Math.max(0, limit - used)
  return { used: Math.max(0, used), limit, remaining }
}

export function quotaText(quota: SmsSendQuota | null | undefined): string {
  if (!quota) return ''
  return `发短信配额剩余 ${quota.remaining}/${quota.limit}`
}

export function quotaTone(quota: SmsSendQuota | null | undefined): 'ok' | 'warn' | 'bad' | 'mute' {
  if (!quota) return 'mute'
  if (quota.remaining <= 0) return 'bad'
  if (quota.remaining <= 5) return 'warn'
  return 'ok'
}

export function validateSmsSend(to: string, content: string): string {
  const phoneError = validateE164(to)
  if (phoneError) return phoneError.replace('要绑定的手机号', '收件号码')
  if (!content.trim()) return '请填写短信内容。'
  if (content.length > 1600) return '短信内容过长（上限 1600 字符）。'
  return ''
}

/* ---------------- 真实到期倒计时 ---------------- */

export interface DialExpiryInfo {
  /** 剩余完整天数（向下取整）；已过期为负，未知为 null。 */
  days: number | null
  tone: 'ok' | 'warn' | 'bad' | 'mute'
  text: string
}

/** 与 utils/expiry 同语义的最小解析：无时区时间戳按 +08:00（上游存储口径）。 */
function expiryMs(value: string | null | undefined): number | null {
  if (!value) return null
  const match = /^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?)(Z|[+-]\d{2}:?\d{2})?$/i
    .exec(value.trim())
  if (!match) return null
  const time = Date.parse(`${match[1]}T${match[2]}${match[3] ?? '+08:00'}`)
  return Number.isFinite(time) ? time : null
}

/**
 * Dial 真实到期倒计时：expire_at 为余额估算的释放时刻（约 3 个月），
 * <30 天警示、已过期红色。daysLeft（后端完整天数）优先于本地推算。
 */
export function dialExpiryInfo(
  expireAt: string | null | undefined,
  now: number,
  daysLeft?: number | null,
): DialExpiryInfo {
  const target = expiryMs(expireAt)
  let days: number | null = null
  if (typeof daysLeft === 'number' && Number.isFinite(daysLeft)) days = daysLeft
  else if (target !== null) days = Math.floor((target - now) / 86_400_000)
  if (days === null) return { days: null, tone: 'mute', text: '真实到期未知' }
  if ((target !== null && target <= now) || days < 0) {
    return { days, tone: 'bad', text: '已过真实到期' }
  }
  if (days === 0) return { days, tone: 'warn', text: '真实到期不足 1 天' }
  return {
    days,
    tone: days < 30 ? 'warn' : 'ok',
    text: `真实到期剩余 ${days} 天`,
  }
}

/* ---------------- 认领套餐 / 伪支付 ---------------- */

export interface DialPackageInfo {
  kind: 'month' | 'day'
  value: number
  /** 套餐时长补充说明（label 已含时长，如「不超过真实到期」）。 */
  hint: string
}

/** dial-m<n>=n 个月、dial-d<n>=到真实到期日约 n 天；非 Dial 套餐返回 null。 */
export function dialPackageInfo(packageId: string | null | undefined): DialPackageInfo | null {
  const match = /^dial-([md])(\d+)$/.exec((packageId ?? '').trim())
  if (!match) return null
  const value = Number(match[2])
  if (!Number.isInteger(value) || value <= 0) return null
  return match[1] === 'm'
    ? { kind: 'month', value, hint: '不超过真实到期' }
    : { kind: 'day', value, hint: '认领至真实到期' }
}

/** 伪支付占位链接：绝不外跳，下单后直接 check_paid 激活认领。 */
export function isPseudoPayUrl(payUrl: string | null | undefined): boolean {
  return (payUrl ?? '').trim().startsWith('dial-pseudo://')
}

export function isDialOrder(
  order: { provider?: string | null; pay_url?: string | null } | null | undefined,
): boolean {
  return !!order && (isDialProvider(order.provider) || isPseudoPayUrl(order.pay_url))
}

/** 超期类错误友好化：后端原文已说明真实到期，补一句可操作提示。 */
export function friendlyDialOrderError(message: string): string {
  if (/超过.*真实到期|超.*到期/.test(message)) {
    return `${message} 请改选更短的套餐，或先为 Dial 账号充值后同步刷新到期估算。`
  }
  return message
}

/* ---------------- 短信方向 ---------------- */

export function smsDirectionLabel(direction: string | null | undefined): string {
  return direction === 'outbound' ? '已发送' : '已接收'
}

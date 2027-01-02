export type Tone = 'ok' | 'warn' | 'bad' | 'info' | 'brand' | 'mute'

export interface StatusMeta {
  label: string
  tone: Tone
}

const STATUS_MAP: Record<string, StatusMeta> = {
  // 账号
  active: { label: '正常', tone: 'ok' },
  need_relogin: { label: '需重登', tone: 'warn' },
  banned: { label: '已封禁', tone: 'bad' },
  disabled: { label: '已禁用', tone: 'mute' },
  // 号码
  unpaid: { label: '待支付', tone: 'warn' },
  expired: { label: '已过期', tone: 'mute' },
  released: { label: '已收回', tone: 'mute' },
  // 订单
  created: { label: '已创建', tone: 'info' },
  pending: { label: '处理中', tone: 'warn' },
  paid: { label: '已支付', tone: 'ok' },
  cancelled: { label: '已取消', tone: 'mute' },
  failed: { label: '失败', tone: 'bad' },
  refunded: { label: '已退款', tone: 'info' },
  selected: { label: '已选', tone: 'info' },
  // 注册状态
  none: { label: '未开始', tone: 'mute' },
  fetching_mail: { label: '获取邮箱', tone: 'info' },
  mail_created: { label: '创建邮箱', tone: 'info' },
  code_sent: { label: '发送验证码', tone: 'info' },
  code_received: { label: '收到验证码', tone: 'info' },
  signed_up: { label: '提交注册', tone: 'info' },
  logged_in: { label: '已登录', tone: 'ok' },
  // Dial guided pending 注册
  dial_pending_coupon: { label: '待 coupon（注册暂停）', tone: 'warn' },
  dial_awaiting_email_code: { label: '待邮箱验证码', tone: 'info' },
  dial_awaiting_phone: { label: '待绑定手机号', tone: 'info' },
  dial_awaiting_sms_code: { label: '待短信验证码', tone: 'info' },
}

export function statusMeta(status: string): StatusMeta {
  return STATUS_MAP[status] ?? { label: status, tone: 'mute' }
}

/** 账号注册流程的六个步骤（按顺序） */
export const REGISTER_STEPS = [
  'fetching_mail',
  'mail_created',
  'code_sent',
  'code_received',
  'signed_up',
  'logged_in',
] as const

export type RegisterStep = (typeof REGISTER_STEPS)[number]

/** 返回 0..6 的完成步数；failed 返回 -1，none 返回 0 */
export function registerProgress(state: string): number {
  if (state === 'failed') return -1
  const idx = REGISTER_STEPS.indexOf(state as RegisterStep)
  return idx < 0 ? 0 : idx + 1
}

export function registerLabel(state: string): string {
  if (state === 'failed') return '注册失败'
  return statusMeta(state).label
}

export const ACCOUNT_STATUS_FILTERS = [
  { label: '全部', value: '' },
  { label: '正常', value: 'active' },
  { label: '需重登', value: 'need_relogin' },
  { label: '已封禁', value: 'banned' },
  { label: '已禁用', value: 'disabled' },
] as const

export const NUMBER_STATUS_FILTERS = [
  { label: '全部', value: '' },
  { label: '生效中', value: 'active' },
  { label: '待支付', value: 'unpaid' },
  { label: '已过期', value: 'expired' },
  { label: '已收回', value: 'released' },
] as const

export const ORDER_STATUS_FILTERS = [
  { label: '全部', value: '' },
  { label: '已创建', value: 'created' },
  { label: '处理中', value: 'pending' },
  { label: '已支付', value: 'paid' },
  { label: '已过期', value: 'expired' },
  { label: '已取消', value: 'cancelled' },
  { label: '失败', value: 'failed' },
] as const

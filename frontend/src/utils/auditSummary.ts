/**
 * 审计日志 payload 可读化纯逻辑：把 JSON 压成键值摘要，
 * 敏感键脱敏、长值截断，原始 JSON 仍保留在折叠区。
 */

export interface PayloadChip {
  key: string
  label: string
  value: string
}

const KEY_LABELS: Record<string, string> = {
  amount: '金额',
  currency: '币种',
  is_public: '前台公开',
  result: '结果',
  reason: '原因',
  keys: '变更项',
  user: '用户',
  username: '用户名',
  email: '邮箱',
  days: '天数',
  count: '数量',
  status: '状态',
  from: '原值',
  to: '新值',
  ip: 'IP',
  ran: '已运行',
  imported: '导入',
  updated: '更新',
  total: '合计',
}

const SECRET_KEY = /(password|passwd|secret|token|cookie|key_hash|authorization|credential)/i
const MAX_CHIPS = 6
const MAX_VALUE = 42

function formatValue(value: unknown): string {
  if (value === null || value === undefined) return '—'
  if (typeof value === 'boolean') return value ? '是' : '否'
  if (Array.isArray(value)) {
    const items = value.slice(0, 4).map((v) => formatValue(v)).join('、')
    return value.length > 4 ? `${items} 等 ${value.length} 项` : items || '空'
  }
  if (typeof value === 'object') {
    const keys = Object.keys(value as Record<string, unknown>)
    return keys.length ? `{${keys.slice(0, 3).join(', ')}${keys.length > 3 ? '…' : ''}}` : '{}'
  }
  const text = String(value)
  return text.length > MAX_VALUE ? `${text.slice(0, MAX_VALUE)}…` : text
}

export function summarizePayload(payload: unknown): PayloadChip[] {
  if (!payload || typeof payload !== 'object' || Array.isArray(payload)) return []
  const chips: PayloadChip[] = []
  for (const [key, value] of Object.entries(payload as Record<string, unknown>)) {
    if (chips.length >= MAX_CHIPS) break
    chips.push({
      key,
      label: KEY_LABELS[key] ?? key,
      value: SECRET_KEY.test(key) ? '••••••' : formatValue(value),
    })
  }
  return chips
}

export type AuditCategory = 'all' | 'auth' | 'account' | 'number' | 'order' | 'site' | 'system'

export const AUDIT_CATEGORIES: { value: AuditCategory; label: string }[] = [
  { value: 'all', label: '全部' },
  { value: 'auth', label: '登录安全' },
  { value: 'account', label: '账号' },
  { value: 'number', label: '号码短信' },
  { value: 'order', label: '订单兑换' },
  { value: 'site', label: '站点用户' },
  { value: 'system', label: '系统' },
]

export function auditCategory(action: string): Exclude<AuditCategory, 'all'> {
  if (action.startsWith('admin_') || action === 'setup_complete') return 'auth'
  if (action.startsWith('account_') || action.startsWith('proxy_')) return 'account'
  if (action.startsWith('number_') || action.startsWith('sms_')) return 'number'
  if (action.startsWith('order_') || action.startsWith('redeem')) return 'order'
  if (action.startsWith('site_') || action.startsWith('api_key_')) return 'site'
  return 'system'
}

/** 发信箱状态文案/色调与发信入口可见性（纯函数，可单测）。 */

export function outboxStatusLabel(status: string | null | undefined): string {
  switch ((status || 'sent').toLowerCase()) {
    case 'failed': return '发送失败'
    case 'sending': return '发送中'
    case 'queued': return '排队中'
    case 'delivered': return '已送达'
    case 'sent': return '已发送'
    default: return status || '已发送'
  }
}

export function outboxStatusTone(status: string | null | undefined): string {
  switch ((status || 'sent').toLowerCase()) {
    case 'failed': return 'bad'
    case 'sending':
    case 'queued': return 'warn'
    case 'delivered':
    case 'sent': return 'ok'
    default: return 'info'
  }
}

/** 发信/发信箱入口仅在支持发信的 provider 号码上显示（kitesim 不显示）。 */
export function canShowSendEntry(
  number: { can_send?: boolean; provider?: string | null } | null | undefined,
): boolean {
  if (!number) return false
  if (typeof number.can_send === 'boolean') return number.can_send
  return number.provider === 'dial'
}

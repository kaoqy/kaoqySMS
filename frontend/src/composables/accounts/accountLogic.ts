import type { AccountProxyBinding, AdminProxy } from '../../api/proxyTypes'
import type { LoginOutcome, SyncResult } from '../../api/types'

/**
 * 账号页纯逻辑（无框架依赖，tests/accounts.test.cjs 直接加载）：
 * 列表参数、代理选项合并/判定、操作结果文案（添加账号载荷见 utils/providers）。
 * API 调用与状态编排在 useAccountsList / useAccountDetail / useAccountForms。
 */

/** 账号清单请求参数：空筛选不传，避免后端按空字符串过滤。 */
export function accountListParams(status: string, query: string, provider = '') {
  return {
    page: 1, size: 100, status: status || undefined, q: query || undefined,
    provider: provider || undefined,
  }
}

/** 表单代理下拉：只列已启用代理，但已选中的停用代理保留可见，避免选中值无对应选项。 */
export function formProxyChoices(proxies: AdminProxy[], selected: string): AdminProxy[] {
  return proxies.filter((proxy) => proxy.status === 'active' || String(proxy.id) === selected)
}

export function formProxyHintText(error: string, loading: boolean): string {
  return error || (loading
    ? '正在读取代理清单…' : '选中后，该账号的登录、保活、选号与短信都会走此代理。')
}

export function isProxyChanged(binding: AccountProxyBinding | null, selected: string): boolean {
  return binding !== null && selected !== String(binding.proxy_id ?? '')
}

/**
 * 当前绑定的代理不在可选清单（已停用/已删除）时，生成一个禁用的占位选项，
 * 让下拉仍能显示当前绑定而不是误显「直连」。
 */
export function unavailableProxyOption(
  binding: AccountProxyBinding | null,
  options: AdminProxy[],
): { id: number; label: string } | null {
  if (!binding || binding.proxy_id === null || options.some((proxy) => proxy.id === binding.proxy_id)) return null
  const label = binding.proxy ? `${binding.proxy.name}（已停用）` : '代理不存在'
  return { id: binding.proxy_id, label: `${label} · #${binding.proxy_id}` }
}

/** 合并分页代理清单（按 id 去重），并把当前绑定且仍启用的代理并入，最后按名称/id 排序。 */
export function mergeProxyOptions(pages: AdminProxy[][], boundProxy: AdminProxy | null): AdminProxy[] {
  const options = new Map<number, AdminProxy>()
  for (const page of pages) for (const proxy of page) options.set(proxy.id, proxy)
  if (boundProxy?.status === 'active') options.set(boundProxy.id, boundProxy)
  return Array.from(options.values()).sort((a, b) => a.name.localeCompare(b.name) || a.id - b.id)
}

export function proxySaveFeedbackText(proxyId: number | null): string {
  return proxyId === null ? '已解除代理绑定，账号将直接连接。' : '已保存代理绑定。'
}

export function syncResultText(result: SyncResult): string {
  return `同步完成：新增 ${result.imported} / 更新 ${result.updated} / 共 ${result.total}`
}

export function verifyResult(data: { valid: boolean; message?: string }): { text: string; tone?: 'warn' } {
  return data.valid ? { text: 'Token 有效' } : { text: data.message || 'Token 已失效', tone: 'warn' }
}

export function manualResultNotice(
  data: { login?: LoginOutcome | null },
  tryLogin: boolean,
): { tone: 'success' | 'warning'; text: string } {
  if (data.login?.ok) return { tone: 'success', text: data.login.message || '已添加并登录' }
  if (tryLogin) return { tone: 'warning', text: data.login?.message || '已添加，但登录失败' }
  return { tone: 'success', text: '已添加账号，未尝试登录' }
}

/** 删除账号错误文案：409 冲突（仍有生效号码）给固定提示，其余透传后端消息。 */
export function removeErrorText(isApiError: boolean, status: number | undefined, message: string | undefined): string {
  if (!isApiError) return '删除账号失败'
  return status === 409 ? '该账号仍有生效号码，无法删除。' : (message ?? '删除账号失败')
}

/**
 * 详情静默刷新后同步编辑表单：仅当字段未被用户改动（仍等于刷新前详情值）时
 * 才跟随新值，避免覆盖正在编辑的内容。
 */
export function mergeEditAfterRefresh(
  edit: { status: string; note: string },
  previous: { status: string; note: string | null },
  result: { status: string; note: string | null },
): { status: string; note: string } {
  return {
    status: edit.status === previous.status ? result.status : edit.status,
    note: edit.note === (previous.note ?? '') ? (result.note ?? '') : edit.note,
  }
}

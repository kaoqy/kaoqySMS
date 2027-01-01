import { computed, nextTick, ref } from 'vue'
import { apiDelete, apiGet, apiPatch, apiPost, ApiError } from '@/api/client'
import type { AccountProxyBinding, AdminProxy } from '@/api/proxyTypes'
import type { Account, AccountDetail, Paged, SyncResult } from '@/api/types'
import type { MessageApi } from '@/feedback'
import { ACCOUNT_STATUS_FILTERS } from '@/utils/labels'
import {
  isProxyChanged, mergeEditAfterRefresh, mergeProxyOptions, proxySaveFeedbackText,
  removeErrorText, syncResultText, unavailableProxyOption, verifyResult,
} from './accounts/accountLogic'

type AccountActionResult = { text: string; tone?: 'ok' | 'warn' | 'bad' }

/**
 * 账号详情弹窗的全部状态与动作：资料编辑、SOCKS5 代理绑定、
 * 同步/重登/验 Token、删除确认。busy/saving/proxySaving 互斥，
 * 详情切换用 detailVersion 丢弃过期响应（语义与原页面一致）。
 */
export function useAccountDetail(deps: { load: () => Promise<void>; message: MessageApi }) {
  const { load, message } = deps
  const busy = ref<string | null>(null)
  const showDetail = ref(false)
  const detailLoading = ref(false)
  const detailError = ref('')
  const detailSaveError = ref('')
  const detailActionResult = ref('')
  const detailActionTone = ref<'ok' | 'warn' | 'bad'>('ok')
  const detailId = ref<number | null>(null)
  const detailEmail = ref('')
  const detail = ref<AccountDetail | null>(null)
  const edit = ref({ status: 'active', note: '' })
  const saving = ref(false)
  const proxyBinding = ref<AccountProxyBinding | null>(null)
  const proxyOptions = ref<AdminProxy[]>([])
  const selectedProxy = ref('')
  const proxyLoading = ref(true)
  const proxyLoadError = ref('')
  const proxySaving = ref(false)
  const proxySelect = ref<HTMLSelectElement | null>(null)
  const proxyFeedback = ref<{ tone: 'ok' | 'bad'; text: string } | null>(null)
  const proxyChanged = computed(() => isProxyChanged(proxyBinding.value, selectedProxy.value))
  const unavailableProxy = computed(() => unavailableProxyOption(proxyBinding.value, proxyOptions.value))
  const showRemove = ref(false)
  const removeTarget = ref<Account | null>(null)
  const STATUS_OPTIONS = ACCOUNT_STATUS_FILTERS.filter((option) => option.value !== '')
  let detailVersion = 0

  async function openDetail(id: number | null, email: string) {
    if (id === null) return
    const version = ++detailVersion
    detailId.value = id
    detailEmail.value = email
    showDetail.value = true
    detailLoading.value = true
    detailError.value = ''
    detailSaveError.value = ''
    detailActionResult.value = ''
    detail.value = null
    proxyBinding.value = null
    proxyOptions.value = []
    selectedProxy.value = ''
    proxyLoading.value = true
    proxyLoadError.value = ''
    proxyFeedback.value = null
    try {
      const data = await apiGet<AccountDetail>(`/admin/accounts/${id}`)
      if (version !== detailVersion || !showDetail.value) return
      detail.value = data
      edit.value = { status: data.status, note: data.note ?? '' }
      void loadProxyOptions(id, version)
    } catch (err) {
      if (version === detailVersion) detailError.value = err instanceof ApiError ? err.message : '加载账号详情失败'
    } finally {
      if (version === detailVersion) detailLoading.value = false
    }
  }

  async function loadProxyOptions(id: number, version: number) {
    const isCurrent = () => showDetail.value && detailVersion === version && detail.value?.id === id
    proxyLoading.value = true
    proxyLoadError.value = ''
    try {
      const size = 200
      const params = { size, status: 'active' }
      const [binding, first] = await Promise.all([
        apiGet<AccountProxyBinding>(`/admin/accounts/${id}/proxy`),
        apiGet<Paged<AdminProxy>>('/admin/proxies', { ...params, page: 1 }),
      ])
      if (!isCurrent()) return
      const pages = [first.items]
      for (let page = 2; page <= Math.ceil(first.total / first.size); page++) {
        const next = await apiGet<Paged<AdminProxy>>('/admin/proxies', { ...params, page })
        if (!isCurrent()) return
        pages.push(next.items)
      }
      proxyOptions.value = mergeProxyOptions(pages, binding.proxy)
      proxyBinding.value = binding
      selectedProxy.value = String(binding.proxy_id ?? '')
    } catch (err) {
      if (isCurrent()) proxyLoadError.value = err instanceof ApiError ? err.message : '加载代理失败'
    } finally {
      if (isCurrent()) proxyLoading.value = false
    }
  }

  function retryProxyOptions() {
    if (detail.value) void loadProxyOptions(detail.value.id, detailVersion)
  }

  async function saveProxy() {
    const account = detail.value
    if (!account || !proxyChanged.value || proxyLoading.value || proxySaving.value || saving.value || busy.value) return
    const version = detailVersion
    const isCurrent = () => showDetail.value && detailVersion === version && detail.value?.id === account.id
    proxySaving.value = true
    proxyFeedback.value = null
    try {
      const binding = await apiPatch<AccountProxyBinding>(`/admin/accounts/${account.id}/proxy`, {
        proxy_id: selectedProxy.value === '' ? null : Number(selectedProxy.value),
      })
      if (isCurrent() && detail.value) {
        proxyBinding.value = binding
        selectedProxy.value = String(binding.proxy_id ?? '')
        detail.value = { ...detail.value, proxy_id: binding.proxy_id }
        proxyFeedback.value = { tone: 'ok', text: proxySaveFeedbackText(binding.proxy_id) }
      } else message.success('已保存代理绑定')
      await load()
    } catch (err) {
      const text = err instanceof ApiError ? err.message : '保存代理绑定失败'
      if (isCurrent()) proxyFeedback.value = { tone: 'bad', text }
      else message.error(text)
    } finally {
      proxySaving.value = false
      await nextTick()
      if (isCurrent() && document.activeElement === document.body) proxySelect.value?.focus({ preventScroll: true })
    }
  }

  async function refreshDetail(id: number) {
    if (!showDetail.value || detail.value?.id !== id) return
    const version = detailVersion
    try {
      const result = await apiGet<AccountDetail>(`/admin/accounts/${id}`)
      if (!showDetail.value || version !== detailVersion || detail.value?.id !== id) return
      edit.value = mergeEditAfterRefresh(edit.value, detail.value, result)
      detail.value = result
    } catch {
      // Detail refresh failure does not roll back the completed account action.
    }
  }

  async function saveEdit() {
    const d = detail.value
    if (!d || saving.value || proxySaving.value || busy.value) return
    const version = detailVersion
    saving.value = true
    detailSaveError.value = ''
    try {
      const updated = await apiPatch<Account>(`/admin/accounts/${d.id}`, {
        status: edit.value.status, note: edit.value.note.trim(),
      })
      if (version === detailVersion && showDetail.value) detail.value = { ...d, ...updated }
      announceAccountAction(d.id, '账号资料已保存', 'ok')
      await load()
    } catch (err) {
      const text = err instanceof ApiError ? err.message : '保存账号资料失败'
      if (version === detailVersion && showDetail.value) detailSaveError.value = text
      else message.error(text)
    } finally {
      saving.value = false
    }
  }

  function announceAccountAction(id: number, text: string, tone: NonNullable<AccountActionResult['tone']>) {
    if (showDetail.value && detailId.value === id) {
      detailActionResult.value = text
      detailActionTone.value = tone
    } else if (tone === 'bad') message.error(text)
    else if (tone === 'warn') message.warning(text)
    else message.success(text)
  }

  async function runAccountAction(action: string, a: Account, run: () => Promise<AccountActionResult>, fallback: string) {
    if (busy.value || saving.value || proxySaving.value) return
    busy.value = `${action}:${a.id}`
    detailActionResult.value = ''
    try {
      const result = await run()
      announceAccountAction(a.id, result.text, result.tone ?? 'ok')
      await Promise.all([load(), refreshDetail(a.id)])
    } catch (err) {
      announceAccountAction(a.id, err instanceof ApiError ? err.message : fallback, 'bad')
    } finally {
      busy.value = null
    }
  }

  function sync(a: Account) {
    return runAccountAction('sync', a, async () => {
      const result = await apiPost<SyncResult>(`/admin/accounts/${a.id}/sync-numbers`)
      return { text: syncResultText(result) }
    }, '同步号码失败')
  }

  function relogin(a: Account) {
    return runAccountAction('relogin', a, async () => {
      await apiPost(`/admin/accounts/${a.id}/relogin`)
      return { text: '账号已重新登录' }
    }, '重新登录失败')
  }

  function verify(a: Account) {
    return runAccountAction('verify', a, async () => {
      const data = await apiPost<{ valid: boolean; message?: string }>(`/admin/accounts/${a.id}/verify`)
      return verifyResult(data)
    }, '验证 Token 失败')
  }

  function confirmRemove(a: Account) {
    if (busy.value || saving.value) return
    removeTarget.value = a
    showRemove.value = true
  }

  async function remove() {
    const a = removeTarget.value
    if (!a || busy.value || saving.value) return
    showRemove.value = false
    busy.value = `delete:${a.id}`
    try {
      await apiDelete(`/admin/accounts/${a.id}`)
      message.success('账号已删除')
      if (detailId.value === a.id) showDetail.value = false
      await load()
    } catch (err) {
      const text = err instanceof ApiError
        ? removeErrorText(true, err.status, err.message)
        : removeErrorText(false, undefined, undefined)
      announceAccountAction(a.id, text, 'bad')
    } finally {
      busy.value = null
    }
  }

  return {
    busy, showDetail, detailLoading, detailError, detailSaveError,
    detailActionResult, detailActionTone, detailId, detailEmail, detail,
    edit, saving, proxyOptions, selectedProxy, proxyLoading, proxyLoadError,
    proxySaving, proxySelect, proxyFeedback, proxyChanged, unavailableProxy,
    showRemove, removeTarget, STATUS_OPTIONS,
    openDetail, retryProxyOptions, saveProxy, saveEdit,
    sync, relogin, verify, confirmRemove, remove,
  }
}

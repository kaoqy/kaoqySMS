import { onMounted, onUnmounted, ref } from 'vue'
import { apiGet, ApiError } from '@/api/client'
import type { Account, Paged } from '@/api/types'
import { createVisibilityPoller } from '@/utils/polling'
import { useQueryFilters } from '@/utils/useQueryFilters'
import { accountListParams } from './accounts/accountLogic'

/**
 * 账号清单：筛选（URL query 同步）、加载与可见性轮询。
 * 沿用原页面的 ticket 编排语义：只有最新一次加载能写回状态，
 * 静默刷新失败不打扰已有清单，卸载后丢弃在途结果。
 */
export function useAccountsList() {
  const accounts = ref<Account[]>([])
  const total = ref(0)
  const loading = ref(true)
  const error = ref('')
  const status = ref('')
  const provider = ref('')
  const q = ref('')
  const appliedQuery = ref('')
  useQueryFilters({ status, provider, q: appliedQuery })
  q.value = appliedQuery.value
  const lastUpdated = ref('')
  const refreshing = ref(false)
  let poller: ReturnType<typeof createVisibilityPoller> | undefined
  let listVersion = 0
  let alive = true
  let silentLoading = false

  async function load(silent = false) {
    if (silent && (loading.value || silentLoading)) return
    if (silent) { silentLoading = true; refreshing.value = true }
    else {
      loading.value = true
      error.value = ''
    }
    const version = ++listVersion
    try {
      const data = await apiGet<Paged<Account>>('/admin/accounts', accountListParams(status.value, appliedQuery.value, provider.value))
      if (!alive || version !== listVersion) return
      accounts.value = data.items
      total.value = data.total
      error.value = ''
      lastUpdated.value = new Date().toISOString()
    } catch (err) {
      if (!alive || version !== listVersion) return
      if (!silent) error.value = err instanceof ApiError ? err.message : '加载账号失败'
    } finally {
      if (silent) { silentLoading = false; refreshing.value = false }
      else if (alive && version === listVersion) loading.value = false
    }
  }

  function applySearch() {
    if (appliedQuery.value !== q.value.trim()) accounts.value = []
    appliedQuery.value = q.value.trim()
    void load()
  }

  function setStatus(value: string) {
    if (status.value === value) return
    status.value = value
    accounts.value = []
    applySearch()
  }

  function setProvider(value: string) {
    if (provider.value === value) return
    provider.value = value
    accounts.value = []
    applySearch()
  }

  function clearFilters() {
    status.value = ''
    provider.value = ''
    q.value = ''
    accounts.value = []
    applySearch()
  }

  onMounted(() => {
    void load()
    // 只有标签页可见时才轮询；切回来时立刻补一次静默刷新，不必再等 8 秒。
    poller = createVisibilityPoller({
      intervalMs: 8000,
      tick: () => load(true),
      onResume: () => load(true),
    })
    poller.start()
  })
  onUnmounted(() => {
    alive = false
    listVersion++
    poller?.stop()
    poller = undefined
  })

  return {
    accounts, total, loading, error, status, provider, q, appliedQuery,
    lastUpdated, refreshing, load, applySearch, setStatus, setProvider, clearFilters,
  }
}

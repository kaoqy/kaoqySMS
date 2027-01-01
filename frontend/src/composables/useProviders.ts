import { ref } from 'vue'
import { apiGet, ApiError } from '@/api/client'
import type { Provider, ProviderList } from '@/api/types'
import { providerDisplayName } from '@/utils/providers'

/**
 * 上游插件清单（筛选/徽标/选号/添加账号共用）。
 * 短缓存避免多页重复拉取；启停等写操作会经 client 缓存失效自动刷新。
 * 加载失败不阻断页面：筛选保留当前值、徽标回落插件 id。
 */
export function useProviders() {
  const providers = ref<Provider[]>([])
  const loading = ref(false)
  const error = ref('')
  let loaded = false
  let inflight: Promise<void> | null = null

  function load(force = false): Promise<void> {
    if (inflight) return inflight
    if (loaded && !force) return Promise.resolve()
    loading.value = true
    error.value = ''
    inflight = apiGet<ProviderList>('/admin/providers', undefined, { cacheTtlMs: 15_000 })
      .then((data) => {
        providers.value = data.items ?? []
        loaded = true
      })
      .catch((err) => {
        error.value = err instanceof ApiError ? err.message : '读取上游插件失败'
      })
      .finally(() => {
        loading.value = false
        inflight = null
      })
    return inflight
  }

  function nameOf(id: string | null | undefined): string {
    return providerDisplayName(providers.value, id)
  }

  /** 启停/添加后用服务端返回的插件对象就地更新，避免整表重拉。 */
  function upsert(provider: Provider) {
    const index = providers.value.findIndex((item) => item.id === provider.id)
    if (index >= 0) providers.value.splice(index, 1, provider)
    else providers.value.push(provider)
    loaded = true
  }

  return { providers, loading, error, load, nameOf, upsert }
}

export type ProvidersState = ReturnType<typeof useProviders>

import { watch, type Ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

/**
 * 筛选条件与 URL query 双向同步：
 * - 刷新/分享链接/浏览器后退都能恢复筛选状态
 * - 用 replace 而非 push，点筛选不污染历史栈
 * - 只写非默认值，URL 保持干净
 *
 * fields: query 键 -> ref；ref 值统一按字符串/布尔处理（布尔写 '1'）。
 */
export function useQueryFilters(fields: Record<string, Ref<string> | Ref<boolean>>): void {
  const route = useRoute()
  const router = useRouter()

  // 初始化：URL -> ref（只接受字符串形态，避免 ?x[]= 注入数组）
  for (const [key, target] of Object.entries(fields)) {
    const raw = route.query[key]
    if (typeof raw !== 'string') continue
    if (typeof target.value === 'boolean') target.value = raw === '1' || raw === 'true'
    else target.value = raw
  }

  watch(
    Object.values(fields),
    () => {
      const query: Record<string, string> = {}
      for (const [key, value] of Object.entries(route.query)) {
        if (!(key in fields) && typeof value === 'string') query[key] = value
      }
      for (const [key, target] of Object.entries(fields)) {
        const value = target.value
        if (value === true) query[key] = '1'
        else if (typeof value === 'string' && value !== '') query[key] = value
      }
      const current = JSON.stringify(route.query)
      if (JSON.stringify(query) !== current) {
        void router.replace({ query })
      }
    },
    { flush: 'post' },
  )
}

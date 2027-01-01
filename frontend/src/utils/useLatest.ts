import { onBeforeUnmount, ref, type Ref } from 'vue'

/**
 * 「只认最新一次请求」编排：统一各管理页手写的 ticket/alive/loading 样板。
 *
 * - run() 自动取消上一次未完成的请求（AbortController 真取消，不只是丢响应）
 * - 组件卸载自动取消，旧响应永不回写
 * - loading 只由最新一次请求收尾
 *
 * 用法：
 *   const { loading, run } = useLatest()
 *   async function load() {
 *     await run(async (signal) => {
 *       const data = await apiGet('/admin/x', params, { signal })
 *       rows.value = data.items
 *     }, (err) => { error.value = errorText(err) })
 *   }
 */
export interface LatestRunner {
  loading: Ref<boolean>
  run: (
    task: (signal: AbortSignal) => Promise<void>,
    onError?: (err: unknown) => void,
  ) => Promise<void>
  cancel: () => void
}

export function useLatest(initialLoading = false): LatestRunner {
  const loading = ref(initialLoading)
  let controller: AbortController | undefined
  let ticket = 0
  let alive = true

  async function run(
    task: (signal: AbortSignal) => Promise<void>,
    onError?: (err: unknown) => void,
  ): Promise<void> {
    const mine = ++ticket
    controller?.abort()
    controller = new AbortController()
    loading.value = true
    try {
      await task(controller.signal)
    } catch (err) {
      // 被新请求/卸载取消的错误不算失败，不打扰用户。
      if (alive && mine === ticket && !controller.signal.aborted) onError?.(err)
    } finally {
      if (alive && mine === ticket) loading.value = false
    }
  }

  function cancel(): void {
    ticket++
    controller?.abort()
    loading.value = false
  }

  onBeforeUnmount(() => {
    alive = false
    cancel()
  })

  return { loading, run, cancel }
}

import { onMounted, onUnmounted, readonly, ref } from 'vue'
import { createVisibilityPoller, type VisibilityPoller } from './polling'

const now = ref(Date.now())
let owners = 0
let poller: VisibilityPoller | undefined
const sync = () => { now.value = Date.now() }

/**
 * One wall clock for all visible countdown components, rather than a timer per row.
 * The shared interval pauses while the tab is hidden and resyncs immediately on return.
 */
export function useClock() {
  onMounted(() => {
    if (++owners !== 1) return
    sync()
    poller = createVisibilityPoller({ intervalMs: 1000, tick: sync, onResume: sync })
    poller.start()
  })
  onUnmounted(() => {
    if (--owners !== 0) return
    poller?.stop()
    poller = undefined
  })
  return readonly(now)
}

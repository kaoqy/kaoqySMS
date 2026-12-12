import { onMounted, onUnmounted, readonly, ref } from 'vue'

const now = ref(Date.now())
let owners = 0
let timer: number | undefined
const sync = () => { now.value = Date.now() }

/** One wall clock for all visible countdown components, rather than a timer per row. */
export function useClock() {
  onMounted(() => {
    if (++owners !== 1) return
    sync()
    timer = window.setInterval(sync, 1000)
    document.addEventListener('visibilitychange', sync)
  })
  onUnmounted(() => {
    if (--owners !== 0) return
    window.clearInterval(timer)
    timer = undefined
    document.removeEventListener('visibilitychange', sync)
  })
  return readonly(now)
}

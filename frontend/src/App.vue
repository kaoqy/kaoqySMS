<template>
  <div class="route-progress" :class="{ active: navigating }" aria-hidden="true"><span /></div>
  <p v-if="!online" class="offline-banner" role="alert">网络已断开，恢复后数据会自动继续加载。</p>
  <ErrorBoundary><router-view /></ErrorBoundary>
  <FeedbackHost />
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import FeedbackHost from './components/FeedbackHost.vue'
import ErrorBoundary from './components/ErrorBoundary.vue'

const router = useRouter()
const navigating = ref(false)
const online = ref(navigator.onLine)
function syncOnline() { online.value = navigator.onLine }
onMounted(() => {
  window.addEventListener('online', syncOnline)
  window.addEventListener('offline', syncOnline)
})
let progressDone: number | undefined
const stopStart = router.beforeEach(() => {
  window.clearTimeout(progressDone)
  navigating.value = true
})
const stopEnd = router.afterEach(() => {
  window.clearTimeout(progressDone)
  progressDone = window.setTimeout(() => { navigating.value = false }, 180)
})
onBeforeUnmount(() => {
  window.removeEventListener('online', syncOnline)
  window.removeEventListener('offline', syncOnline)
  stopStart()
  stopEnd()
  window.clearTimeout(progressDone)
})
</script>

<style>
.route-progress {
  position: fixed; inset: 0 0 auto; z-index: 3000; height: 3px; pointer-events: none; overflow: hidden;
  opacity: 0; transition: opacity .18s ease;
}
.route-progress.active { opacity: 1; }
.route-progress span {
  display: block; height: 100%; width: 38%; border-radius: 0 2px 2px 0;
  background: linear-gradient(90deg, var(--acc), var(--acc-soft));
  animation: route-slide 1.05s ease-in-out infinite;
}
.offline-banner {
  position: fixed; inset: auto 12px max(12px, env(safe-area-inset-bottom)) 12px; z-index: var(--z-toast);
  margin-inline: auto; width: fit-content; max-width: calc(100vw - 24px);
  padding: 10px 16px; border: 1px solid var(--warn); border-radius: var(--r-md);
  background: var(--warn-soft); color: var(--warn); font-size: var(--fs-13); font-weight: var(--fw-semibold);
  box-shadow: var(--sh-2); text-align: center;
}
@keyframes route-slide { 0% { transform: translateX(-110%); } 100% { transform: translateX(300%); } }
</style>

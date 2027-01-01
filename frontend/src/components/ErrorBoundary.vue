<template>
  <slot v-if="!failed" />
  <section v-else class="error-boundary" role="alert">
    <h2>页面出了点问题</h2>
    <p>当前页面渲染失败，其余功能不受影响。可以重试本页，或返回首页。</p>
    <div class="actions">
      <button type="button" class="retry" @click="retry">重试本页</button>
      <RouterLink to="/" @click="failed = false">返回首页</RouterLink>
    </div>
  </section>
</template>

<script setup lang="ts">
import { onErrorCaptured, ref, watch } from 'vue'
import { useRoute } from 'vue-router'

const route = useRoute()
const failed = ref(false)

// 路由变化自动恢复，避免一个页面崩了之后全站都停在错误屏
watch(() => route.fullPath, () => { failed.value = false })

onErrorCaptured((error) => {
  // chunk 失效由 router 的自愈逻辑处理（自动刷新一次），不在这里拦截
  const message = error instanceof Error ? error.message : String(error)
  if (/dynamically imported module|Importing a module script failed|ChunkLoadError/i.test(message)) return true
  failed.value = true
  console.error('[ErrorBoundary]', error)
  return false
})

function retry() {
  failed.value = false
  // 强制当前路由组件重新挂载
  window.location.reload()
}
</script>

<style scoped>
.error-boundary {
  max-width: 520px; margin: clamp(40px, 12vh, 120px) auto; padding: var(--card-pad);
  border: 1px solid var(--bad); border-radius: var(--r-lg);
  background: var(--bad-soft); color: var(--ink-1); text-align: center;
}
.error-boundary h2 { margin: 0 0 var(--sp-2); font-size: var(--fs-20); }
.error-boundary p { margin: 0 0 var(--sp-4); color: var(--ink-2); font-size: var(--fs-13); line-height: var(--lh-base); }
.actions { display: flex; gap: var(--sp-3); justify-content: center; align-items: center; flex-wrap: wrap; }
.retry {
  min-height: var(--touch); padding: 0 var(--sp-5); border: 0; border-radius: var(--r-md);
  background: var(--acc-solid); color: var(--on-acc); font-weight: var(--fw-semibold); cursor: pointer;
}
.actions a { color: var(--acc-ink); font-weight: var(--fw-semibold); padding: var(--sp-3); }
</style>

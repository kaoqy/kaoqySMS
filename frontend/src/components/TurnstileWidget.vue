<template>
  <div class="turnstile-field">
    <div ref="host" class="turnstile-host" :data-sitekey="siteKey" />
    <p v-if="loadError" class="notice bad" role="alert"><Icon name="alert" :size="16" />{{ loadError }}</p>
  </div>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import Icon from '@/components/Icon.vue'

const props = defineProps<{ siteKey: string }>()
const emit = defineEmits<{ 'update:token': [token: string] }>()
const host = ref<HTMLElement | null>(null)
const loadError = ref('')
let widgetId: string | null = null
let scriptPromise: Promise<void> | null = null
let live = true

function loadScript(): Promise<void> {
  if (scriptPromise) return scriptPromise
  scriptPromise = new Promise<void>((resolve, reject) => {
    if ((window as unknown as { turnstile?: unknown }).turnstile) { resolve(); return }
    const existing = document.querySelector<HTMLScriptElement>('script[data-turnstile]')
    if (existing) {
      existing.addEventListener('load', () => resolve(), { once: true })
      existing.addEventListener('error', () => reject(new Error('load')), { once: true })
      return
    }
    const script = document.createElement('script')
    script.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit'
    script.async = true
    script.defer = true
    script.dataset.turnstile = '1'
    script.addEventListener('load', () => resolve(), { once: true })
    script.addEventListener('error', () => reject(new Error('load')), { once: true })
    document.head.append(script)
  })
  return scriptPromise
}

async function render() {
  if (!props.siteKey || !host.value) return
  loadError.value = ''
  try {
    await loadScript()
    if (!live || !host.value) return
    const turnstile = (window as unknown as { turnstile?: { render: Function; remove: Function } }).turnstile
    if (!turnstile) throw new Error('missing')
    if (widgetId) turnstile.remove(widgetId)
    widgetId = turnstile.render(host.value, {
      sitekey: props.siteKey,
      callback: (token: string) => emit('update:token', token),
      'expired-callback': () => emit('update:token', ''),
      'error-callback': () => { emit('update:token', ''); loadError.value = '人机验证加载失败，请刷新页面重试。' },
    })
  } catch {
    if (live) loadError.value = '无法加载 Cloudflare 人机验证，请检查网络或稍后重试。'
  }
}

function reset() {
  emit('update:token', '')
  const turnstile = (window as unknown as { turnstile?: { reset: Function } }).turnstile
  if (widgetId && turnstile) {
    try { turnstile.reset(widgetId) } catch { /* 小部件已卸载 */ }
  }
}
defineExpose({ reset })
watch(() => props.siteKey, () => { widgetId = null; void render() })
onMounted(() => { void render() })
onBeforeUnmount(() => {
  live = false
  const turnstile = (window as unknown as { turnstile?: { remove: Function } }).turnstile
  if (widgetId && turnstile) { try { turnstile.remove(widgetId) } catch { /* ignore */ } }
})
</script>

<style scoped>
.turnstile-field { display: grid; gap: 6px; min-width: 0; }
.turnstile-host { min-height: 65px; max-width: 100%; overflow: hidden; }
.turnstile-host:empty::before {
  content: '正在加载人机验证…'; display: flex; align-items: center; min-height: 65px;
  color: var(--ink-3); font-size: var(--fs-12);
}
</style>

<template>
  <section class="sd-stack" :aria-label="label" :aria-busy="loading">
    <slot name="toolbar" :busy="loading" :reload="reload" />
    <p v-if="loading && data" class="sd-waiting" role="status">
      <span class="spin" aria-hidden="true" />正在更新{{ label }}…
    </p>
    <div v-if="error" class="notice bad" role="alert">
      <Icon name="alert" :size="17" /><span>{{ error }}</span>
      <AppButton variant="outline" size="sm" @click="reload">重试</AppButton>
    </div>
    <template v-if="data">
      <slot v-if="data.items.length" :items="data.items" />
      <slot v-else name="empty" />
      <DeskPager v-if="data.total > 0" :label="`${label}分页`" :total="data.total" :size="data.size"
        :page="data.page" :busy="loading" @change="load" />
    </template>
    <template v-else-if="loading">
      <div class="sd-skeleton" role="status" :aria-label="`正在读取${label}`">
        <span class="skeleton skeleton-line mid" /><span class="skeleton skeleton-line" />
        <span class="skeleton skeleton-line short" /><span class="skeleton skeleton-card" />
      </div>
    </template>
    <slot v-else-if="!error" name="empty" />
  </section>
</template>

<script setup lang="ts" generic="T">
import { onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import AppButton from '@/components/AppButton.vue'
import Icon from '@/components/Icon.vue'
import { ApiError, apiGet } from '@/api/client'
import type { Paged } from '@/api/types'
import DeskPager from './DeskPager.vue'
import './siteDesk.css'

type ListResponse = Paged<T> & { countries?: string[] }
const props = defineProps<{
  label: string
  path: string
  params?: Record<string, unknown>
  revision?: number
}>()
const emit = defineEmits<{ loaded: [data: ListResponse]; fail: [error: unknown] }>()
defineSlots<{
  default: (props: { items: T[] }) => unknown
  toolbar?: (props: { busy: boolean; reload: () => void }) => unknown
  empty: () => unknown
}>()
const data = shallowRef<ListResponse | null>(null)
const loading = ref(true)
const error = ref('')
let request = 0
let page = 1
let paramTimer: number | undefined
let mounted = true

// Only the latest request can update the list. Page shrinkage can follow a filter or a concurrent change.
async function load(target = page) {
  if (!mounted) return
  if (paramTimer !== undefined) {
    window.clearTimeout(paramTimer)
    paramTimer = undefined
  }
  const ticket = ++request
  loading.value = true
  error.value = ''
  page = target
  try {
    const result = await apiGet<ListResponse>(props.path, { ...props.params, page: target, size: 20 })
    if (!mounted || ticket !== request) return
    const last = Math.max(1, Math.ceil(result.total / Math.max(1, result.size)))
    if (target > last) { await load(last); return }
    data.value = result
    page = result.page
    emit('loaded', result)
  } catch (err) {
    if (!mounted || ticket !== request) return
    // Keep the previous rows when a refresh fails; only a first load has nothing to show.
    error.value = err instanceof ApiError && err.status === 429
      ? '请求过于频繁，请稍后重试。'
      : `无法读取${props.label}，请重试。`
    emit('fail', err)
  } finally {
    if (mounted && ticket === request) loading.value = false
  }
}
function reload() { void load() }
// Filter chips can be clicked in quick succession: wait for the burst to settle before
// asking the server again. The ticket in load() still drops any older response.
watch(() => [props.path, props.params], () => {
  request++ // Invalidate the old response before the debounce window starts.
  page = 1
  error.value = ''
  data.value = null
  loading.value = true
  if (paramTimer !== undefined) window.clearTimeout(paramTimer)
  paramTimer = window.setTimeout(() => {
    paramTimer = undefined
    void load(1)
  }, 180)
})
watch(() => props.revision, reload)
onMounted(reload)
onBeforeUnmount(() => {
  mounted = false
  request++
  if (paramTimer !== undefined) window.clearTimeout(paramTimer)
})
</script>

<template>
  <section class="sd-stack" :aria-label="label">
    <slot name="toolbar" :busy="loading" :reload="reload" />
    <p v-if="loading" class="sd-waiting" role="status"><span class="spin" aria-hidden="true" />正在读取{{ label }}…</p>
    <div v-else-if="error" class="notice bad" role="alert">
      <Icon name="alert" :size="17" /><span>{{ error }}</span>
      <AppButton variant="outline" size="sm" @click="reload">重试</AppButton>
    </div>
    <slot v-else-if="data?.items.length" :items="data.items" />
    <slot v-else name="empty" />
    <DeskPager v-if="data && data.total > 0" :label="`${label}分页`" :total="data.total" :size="data.size"
      :page="data.page" :busy="loading" @change="load" />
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

// Only the latest request can update the list. Page shrinkage can follow a filter or a concurrent change.
async function load(target = page) {
  const ticket = ++request
  loading.value = true
  error.value = ''
  page = target
  try {
    const result = await apiGet<ListResponse>(props.path, { ...props.params, page: target, size: 20 })
    if (ticket !== request) return
    const last = Math.max(1, Math.ceil(result.total / Math.max(1, result.size)))
    if (target > last) { await load(last); return }
    data.value = result
    page = result.page
    emit('loaded', result)
  } catch (err) {
    if (ticket !== request) return
    data.value = null
    error.value = err instanceof ApiError && err.status === 429
      ? '请求过于频繁，请稍后重试。'
      : `无法读取${props.label}，请重试。`
    emit('fail', err)
  } finally {
    if (ticket === request) loading.value = false
  }
}
function reload() { void load() }
watch(() => props.params, () => { data.value = null; void load(1) })
watch(() => props.revision, reload)
onMounted(reload)
onBeforeUnmount(() => { request++ })
</script>

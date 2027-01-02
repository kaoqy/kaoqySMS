<template>
  <section class="outbox" :aria-busy="loading">
    <p v-if="error" class="notice bad" role="alert">
      <Icon name="alert" :size="15" /><span>{{ error }}</span>
      <button type="button" class="btn btn-outline btn-sm" @click="reload">重试</button>
    </p>
    <SkeletonRows v-else-if="loading && !items.length" :rows="3" label="正在读取发信箱" />
    <EmptyState v-else-if="!items.length" icon="send" title="还没有发出短信"
      hint="从支持发信的号码发送后，记录会出现在这里。" />
    <template v-else>
      <ul class="outbox-list" role="list">
        <li v-for="item in items" :key="item.id" class="outbox-row cv-row">
          <div class="outbox-main">
            <p class="outbox-route mono">
              <span>{{ item.phone_display || item.phone_number || '—' }}</span>
              <Icon name="arrowRight" :size="13" />
              <strong>{{ item.receiver || '—' }}</strong>
            </p>
            <p class="outbox-content">{{ item.content }}</p>
            <p class="outbox-meta">
              <time v-if="item.fetched_at" class="mono" :datetime="item.fetched_at">{{ dateTime(item.fetched_at) }}</time>
              <span v-if="admin && item.sender_username">· {{ item.sender_username }}</span>
            </p>
          </div>
          <span class="pill" :class="statusTone(item.status)">{{ statusLabel(item.status) }}</span>
        </li>
      </ul>
      <div class="outbox-foot">
        <span class="faint">已显示 {{ items.length }} / {{ total }} 条</span>
        <AppButton v-if="items.length < total" size="sm" variant="outline"
          :loading="loading" @click="loadMore">加载更多</AppButton>
        <AppButton size="sm" variant="ghost" :loading="loading" @click="reload">
          <template #icon><Icon name="refresh" :size="14" /></template>刷新
        </AppButton>
      </div>
    </template>
  </section>
</template>

<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import AppButton from './AppButton.vue'
import EmptyState from './EmptyState.vue'
import Icon from './Icon.vue'
import SkeletonRows from './SkeletonRows.vue'
import { apiGet, ApiError } from '@/api/client'
import type { OutboxItem, Paged } from '@/api/types'
import { dateTime } from '@/utils/time'
import { outboxStatusLabel, outboxStatusTone } from '@/utils/outbox'

const props = withDefaults(defineProps<{
  /** 发信箱接口：站点 /site/my/outbox，管理员 /admin/sms/outbox。 */
  endpoint: string
  admin?: boolean
  params?: Record<string, string | number>
  /** 外部刷新信号（发送成功后 +1）。 */
  revision?: number
}>(), { admin: false, revision: 0, params: () => ({}) })
const emit = defineEmits<{ fail: [error: unknown] }>()

const PAGE_SIZE = 20
const items = ref<OutboxItem[]>([])
const total = ref(0)
const loading = ref(true)
const error = ref('')
let page = 0
let ticket = 0
let controller: AbortController | undefined
let mounted = true

const statusLabel = outboxStatusLabel
const statusTone = outboxStatusTone

async function load(target: number, append: boolean) {
  if (!mounted) return
  const mine = ++ticket
  controller?.abort()
  controller = new AbortController()
  loading.value = true
  error.value = ''
  try {
    const data = await apiGet<Paged<OutboxItem>>(props.endpoint,
      { ...props.params, page: target, size: PAGE_SIZE }, { signal: controller.signal })
    if (!mounted || mine !== ticket) return
    total.value = data.total
    page = data.page
    if (append) {
      // 加载更多去重：并发新记录插入时页间可能重叠。
      const seen = new Set(items.value.map((i) => i.id))
      items.value = [...items.value, ...data.items.filter((i) => !seen.has(i.id))]
    } else {
      items.value = data.items
    }
  } catch (err) {
    if (!mounted || mine !== ticket) return
    if ((err as { name?: string })?.name === 'AbortError') return
    error.value = err instanceof ApiError ? err.message : '发信箱读取失败，请稍后重试'
    emit('fail', err)
  } finally {
    if (mine === ticket) loading.value = false
  }
}
function reload() { void load(1, false) }
function loadMore() { if (!loading.value) void load(page + 1, true) }

onMounted(reload)
watch(() => props.revision, (v, old) => { if (v !== old) reload() })
onBeforeUnmount(() => { mounted = false; controller?.abort() })
</script>

<style scoped>
.outbox { display: grid; gap: 8px; min-width: 0; }
.outbox-list {
  display: grid; border: 1px solid var(--line); border-radius: var(--r-lg);
  background: var(--surface); box-shadow: var(--sh-1), inset 0 1px 0 var(--surface-hi, transparent);
  overflow: hidden;
}
.outbox-row {
  display: flex; align-items: flex-start; gap: 10px;
  padding: 9px 12px; min-width: 0;
}
.outbox-row + .outbox-row { border-top: 1px solid var(--line); }
.outbox-main { display: grid; gap: 2px; min-width: 0; margin-right: auto; }
.outbox-route {
  display: flex; flex-wrap: wrap; align-items: center; gap: 5px;
  font-size: var(--fs-12); color: var(--ink-2); overflow-wrap: anywhere;
}
.outbox-route strong { color: var(--ink-1); }
.outbox-content { font-size: var(--fs-13); line-height: var(--lh-snug); overflow-wrap: anywhere; }
.outbox-meta { font-size: var(--fs-11); color: var(--ink-3); }
.outbox-foot {
  display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px;
  font-size: var(--fs-12);
}
.outbox-foot .faint { margin-right: auto; }
@media (max-width: 640px) {
  .outbox-row { padding: 8px 10px; gap: 8px; }
  .outbox-content { font-size: var(--fs-12); }
  .outbox-foot .btn { min-height: 40px; }
}
</style>

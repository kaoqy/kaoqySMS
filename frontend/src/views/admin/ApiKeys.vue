<template>
  <section class="key-sheet" aria-labelledby="admin-api-keys-title" :aria-busy="loading">
    <header class="key-head">
      <div>
        <p class="eyebrow">AGENT ACCESS</p>
        <h2 id="admin-api-keys-title" class="section-title">API Key</h2>
        <p class="faint intro">站点用户为 MCP 接入创建的凭据。这里只显示前缀；撤销后 Agent 立即失去访问。</p>
      </div>
      <AppButton size="sm" variant="outline" :loading="loading" @click="load(page)">
        <template #icon><Icon name="refresh" :size="15" /></template>刷新
      </AppButton>
    </header>

    <div class="key-filters">
      <form class="search-form" role="search" @submit.prevent="applySearch">
        <AppInput v-model="q" icon="search" type="search" placeholder="搜索用户、Key 名称或前缀" aria-label="搜索 API Key" />
        <AppButton type="submit" size="sm" variant="outline">搜索</AppButton>
      </form>
      <DeskFilters :model-value="state" :options="STATE_FILTERS" label="按 Key 状态筛选" @update:model-value="setState" />
    </div>

    <p v-if="!loading && !error" class="result-count faint" role="status">
      显示 <strong class="mono">{{ rows.length }}</strong> / <strong class="mono">{{ total }}</strong> 个 Key
      <template v-if="appliedQuery"> · 搜索「{{ appliedQuery }}」</template>
    </p>

    <DeskState v-if="error" kind="error" title="无法读取 API Key" :hint="error">
      <template #action><AppButton variant="outline" size="sm" @click="load(page)">重试</AppButton></template>
    </DeskState>
    <DeskState v-else-if="loading && !rows.length" kind="loading" icon="clock" title="正在读取 API Key…" />
    <DeskState v-else-if="!rows.length" icon="key" :title="state || appliedQuery ? '没有匹配的 Key' : '尚无 API Key'"
      :hint="state || appliedQuery ? '可以清除筛选后重试。' : '站点用户在「我的工作台 → API / MCP」创建后会出现在这里。'">
      <template v-if="state || appliedQuery" #action><AppButton variant="outline" size="sm" @click="clearFilters">清除筛选</AppButton></template>
    </DeskState>

    <template v-if="rows.length">
      <div class="key-columns eyebrow" aria-hidden="true"><span>Key / 用户</span><span>号码范围</span><span>使用</span><span>状态</span></div>
      <ul class="key-list" role="list">
        <li v-for="key in rows" :key="key.id" class="key-row">
          <div class="key-identity">
            <strong>{{ key.name }}</strong>
            <code class="mono key-prefix">{{ key.prefix }}</code>
            <p class="faint secondary">{{ key.username || `用户 #${key.user_id}` }} · 创建于 {{ key.created_at ? dateTime(key.created_at) : '—' }}</p>
          </div>
          <div class="key-scope">
            <span class="cell-label">号码范围</span>
            <span v-if="key.all_numbers" class="pill mute">全部号码</span>
            <span v-else class="pill info">指定 {{ key.numbers.length }} 个</span>
            <p v-if="key.numbers.length" class="faint secondary scope-list">
              {{ key.numbers.map(n => formatPhone(n.phone_display)).join('、') }}
            </p>
          </div>
          <div class="key-usage">
            <span class="cell-label">使用</span>
            <span><strong class="mono">{{ formatInt(key.request_count) }}</strong> 次</span>
            <span class="faint secondary">{{ key.last_used_at ? `最近 ${dateTime(key.last_used_at)}` : '尚未使用' }}</span>
            <span v-if="key.expires_at" class="faint secondary">到期 {{ dateTime(key.expires_at) }}</span>
          </div>
          <div class="key-state">
            <span class="cell-label">状态</span>
            <span class="pill" :class="key.state === 'active' ? 'ok' : key.state === 'expired' ? 'warn' : 'bad'">
              <span class="dot" aria-hidden="true" />{{ stateLabel(key.state) }}
            </span>
            <AppButton v-if="key.state === 'active'" size="sm" variant="ghost" :loading="revoking === key.id"
              :disabled="revoking !== null" :aria-label="`撤销 ${key.username || '用户'} 的 API Key ${key.name}`"
              @click="confirmRevoke(key)">撤销</AppButton>
          </div>
        </li>
      </ul>
      <nav class="key-pager" aria-label="API Key 分页">
        <p class="faint" role="status">第 <strong class="mono">{{ page }}</strong> / {{ pages }} 页</p>
        <div v-if="pages > 1" class="key-actions">
          <AppButton size="sm" variant="outline" :disabled="loading || page <= 1" @click="load(page - 1)">上一页</AppButton>
          <AppButton size="sm" variant="outline" :disabled="loading || page >= pages" @click="load(page + 1)">下一页</AppButton>
        </div>
      </nav>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useDialog, useMessage } from 'naive-ui'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import DeskFilters from '@/components/admin/DeskFilters.vue'
import DeskState from '@/components/admin/DeskState.vue'
import Icon from '@/components/Icon.vue'
import { apiDelete, apiGet, ApiError } from '@/api/client'
import type { AdminApiKey, Paged } from '@/api/types'
import { formatInt, formatPhone } from '@/utils/format'
import { dateTime } from '@/utils/time'

const message = useMessage()
const dialog = useDialog()
const rows = ref<AdminApiKey[]>([])
const total = ref(0)
const page = ref(1)
const size = 20
const state = ref('')
const q = ref('')
const appliedQuery = ref('')
const loading = ref(true)
const error = ref('')
const revoking = ref<number | null>(null)
let request = 0

const STATE_FILTERS = [
  { label: '全部', value: '' },
  { label: '生效', value: 'active' },
  { label: '已撤销', value: 'revoked' },
] as const
const pages = computed(() => Math.max(1, Math.ceil(total.value / size)))

function stateLabel(value: AdminApiKey['state']) {
  return value === 'active' ? '生效' : value === 'expired' ? '已过期' : '已撤销'
}
function errorText(err: unknown) {
  return err instanceof ApiError ? err.message : '请求失败，请稍后重试。'
}

async function load(target = 1) {
  const ticket = ++request
  loading.value = true
  error.value = ''
  try {
    const data = await apiGet<Paged<AdminApiKey>>('/admin/api-keys', {
      page: target, size, state: state.value || undefined, q: appliedQuery.value || undefined,
    })
    if (ticket !== request) return
    rows.value = data.items
    total.value = data.total
    page.value = data.page
  } catch (err) {
    if (ticket === request) error.value = errorText(err)
  } finally {
    if (ticket === request) loading.value = false
  }
}

function applySearch() {
  appliedQuery.value = q.value.trim()
  void load(1)
}
function setState(value: string) {
  if (value === state.value) return
  state.value = value
  void load(1)
}
function clearFilters() {
  q.value = ''
  appliedQuery.value = ''
  state.value = ''
  void load(1)
}
function confirmRevoke(key: AdminApiKey) {
  dialog.warning({
    title: '撤销这个 API Key？',
    content: `${key.username || `用户 #${key.user_id}`} 的「${key.name}」会立即失效，正在使用它的 Agent 将收到 401。`,
    positiveText: '撤销 Key',
    negativeText: '取消',
    onPositiveClick: async () => {
      revoking.value = key.id
      try {
        await apiDelete(`/admin/api-keys/${key.id}`)
        message.success('API Key 已撤销')
        await load(page.value)
      } catch (err) {
        message.error(errorText(err))
      } finally {
        revoking.value = null
      }
    },
  })
}

onMounted(() => { void load(1) })
</script>

<style scoped>
.key-sheet { display: grid; gap: 14px; min-width: 0; container-type: inline-size; }
.key-head, .key-filters, .key-pager, .key-actions { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px 12px; }
.key-head { border-bottom: 1px solid var(--line-strong); padding-bottom: 12px; }
.key-head h2 { margin: 3px 0 4px; }
.intro { max-width: 58ch; }
.search-form { display: flex; gap: 6px; flex: 1 1 280px; min-width: 0; }
.search-form :deep(.inp) { flex: 1 1 auto; }
.key-columns, .key-row {
  display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(0, 1.1fr) minmax(0, 1fr) minmax(120px, .6fr);
  gap: 10px clamp(10px, 1.8vw, 22px); align-items: center;
}
.key-columns { padding: 7px 12px; color: var(--ink-3); background: var(--muted-surface); border-radius: var(--r-sm) var(--r-sm) 0 0; font-size: var(--fs-12); }
.key-list { border: 1px solid var(--line); border-radius: 0 0 var(--r-sm) var(--r-sm); overflow: hidden; }
.key-row { padding: 13px 12px; border-top: 1px solid var(--line); background: var(--surface); overflow-wrap: anywhere; }
.key-row:first-child { border-top: 0; }
.key-identity, .key-scope, .key-usage, .key-state { display: grid; gap: 3px; min-width: 0; justify-items: start; }
.key-identity strong { font-size: var(--fs-16); }
.key-prefix { color: var(--acc); font-size: var(--fs-12); }
.secondary { font-size: var(--fs-12); }
.scope-list { max-width: 34ch; }
.cell-label { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
.key-pager { padding-top: 2px; }
@container (max-width: 820px) {
  .key-columns { display: none; }
  .key-row { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .key-identity { grid-column: 1 / -1; }
  .cell-label { position: static; width: auto; height: auto; overflow: visible; clip-path: none; color: var(--ink-3); font-size: var(--fs-12); }
}
@container (max-width: 440px) {
  .key-row { grid-template-columns: minmax(0, 1fr); }
  .search-form { flex: 1 0 100%; }
}
@media (pointer: coarse) { .key-actions .btn, .key-state :deep(.btn) { min-height: 44px; } }
</style>

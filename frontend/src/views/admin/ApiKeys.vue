<template>
  <section class="key-sheet" aria-labelledby="admin-api-keys-title" :aria-busy="loading">
    <header class="key-head">
      <div>
        <p class="eyebrow">AGENT ACCESS</p>
        <h2 id="admin-api-keys-title" class="section-title">API Key</h2>
        <p class="faint intro">站点用户为 MCP 接入创建的凭据。这里只显示前缀；撤销后 Agent 立即失去访问。</p>
      </div>
      <AppButton size="sm" variant="outline" :loading="loading" :disabled="busy" @click="load(page)">
        <template #icon><Icon name="refresh" :size="15" /></template>刷新
      </AppButton>
    </header>

    <div class="key-filters">
      <form class="search-form" role="search" @submit.prevent="applySearch">
        <AppInput v-model="q" icon="search" type="search" placeholder="搜索用户、Key 名称或前缀" aria-label="搜索 API Key" />
        <AppButton type="submit" size="sm" variant="outline">搜索</AppButton>
      </form>
      <DeskFilters :model-value="state" :options="STATE_FILTERS" label="按 Key 状态筛选" @update:model-value="setState" />
      <AppButton v-if="state || appliedQuery" size="sm" variant="ghost" @click="clearFilters">清除筛选</AppButton>
    </div>

    <div v-if="!loading && !error" class="result-count">
      <p class="faint" role="status">
        显示 <strong class="mono">{{ rows.length }}</strong> / <strong class="mono">{{ total }}</strong> 个 Key
        <template v-if="appliedQuery"> · 搜索「{{ appliedQuery }}」</template>
        <template v-if="sort.state.value.key"> · 本页排序</template>
      </p>
      <AppButton size="sm" variant="ghost" :disabled="!rows.length" @click="exportCsv">导出本页 CSV</AppButton>
    </div>

    <DeskState v-if="error" kind="error" title="无法读取 API Key" :hint="error">
      <template #action><AppButton variant="outline" size="sm" @click="load(page)">重试</AppButton></template>
    </DeskState>
    <DeskState v-else-if="loading && !rows.length" kind="loading" icon="clock" title="正在读取 API Key…" />
    <DeskState v-else-if="!rows.length" icon="key" :title="state || appliedQuery ? '没有匹配的 Key' : '尚无 API Key'"
      :hint="state || appliedQuery ? '可以清除筛选后重试。' : '站点用户在「我的工作台 → API / MCP」创建后会出现在这里。'">
      <template v-if="state || appliedQuery" #action><AppButton variant="outline" size="sm" @click="clearFilters">清除筛选</AppButton></template>
    </DeskState>

    <div v-if="selected.size" class="bulk-bar" role="region" aria-label="批量操作">
      <p role="status">已选 <strong class="mono">{{ selected.size }}</strong> 个 Key<template v-if="bulkProgress"> · {{ bulkProgress }}</template></p>
      <div class="key-actions">
        <AppButton size="sm" variant="outline" class="danger-action" :disabled="busy" @click="confirmBulkRevoke">批量撤销</AppButton>
        <AppButton size="sm" variant="ghost" :disabled="busy" @click="clearSelection">清除选择</AppButton>
      </div>
    </div>

    <template v-if="rows.length">
      <div class="sort-bar-wrap">
        <ListSortBar :options="sort.options.value" :state="sort.state.value" note="本页排序" @pick="sort.pick" @flip="sort.flip" />
      </div>
      <div class="key-columns eyebrow">
        <SortHeader label="Key / 用户" sort-key="name" :state="sort.state.value" @toggle="sort.toggle" />
        <SortHeader label="号码范围" sort-key="scope" :state="sort.state.value" @toggle="sort.toggle" />
        <SortHeader label="使用" sort-key="usage" :state="sort.state.value" @toggle="sort.toggle" />
        <SortHeader label="状态" sort-key="state" :state="sort.state.value" @toggle="sort.toggle" />
      </div>
      <ul class="key-list" role="list">
        <li v-for="key in sortedRows" :key="key.id" class="key-row" :class="{ selected: selected.has(key.id) }">
          <div class="key-identity">
            <div class="key-title">
              <label v-if="key.state !== 'revoked'" class="row-check">
                <input type="checkbox" :checked="selected.has(key.id)" :disabled="busy"
                  :aria-label="`选择 API Key ${key.name}`" @change="toggleSelect(key.id, ($event.target as HTMLInputElement).checked)" />
              </label>
              <button type="button" class="key-link" aria-haspopup="dialog" :aria-label="`查看 API Key ${key.name} 详情`" @click="openDetail(key)">
                {{ key.name }} <Icon name="chevronRight" :size="14" />
              </button>
            </div>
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
            <AppButton v-if="key.state !== 'revoked'" size="sm" variant="ghost" class="danger-action" :loading="revoking === key.id"
              :disabled="busy" :aria-label="`撤销 ${key.username || '用户'} 的 API Key ${key.name}`"
              @click="confirmRevoke(key)">撤销</AppButton>
          </div>
        </li>
      </ul>
      <nav class="key-pager" aria-label="API Key 分页">
        <p class="faint" role="status">第 <strong class="mono">{{ page }}</strong> / {{ pages }} 页</p>
        <div v-if="pages > 1" class="key-actions">
          <AppButton size="sm" variant="outline" :disabled="loading || busy || page <= 1" @click="load(page - 1)">上一页</AppButton>
          <AppButton size="sm" variant="outline" :disabled="loading || busy || page >= pages" @click="load(page + 1)">下一页</AppButton>
        </div>
      </nav>
    </template>

    <AppModal v-model="showDetail" title="API Key 详情" :subtitle="detail?.prefix" wide>
      <div v-if="detail" class="detail">
        <header class="detail-title">
          <div>
            <p class="eyebrow">AGENT ACCESS</p>
            <h2>{{ detail.name }}</h2>
            <code class="mono key-prefix">{{ detail.prefix }}</code>
          </div>
          <span class="pill" :class="detail.state === 'active' ? 'ok' : detail.state === 'expired' ? 'warn' : 'bad'">
            <span class="dot" aria-hidden="true" />{{ stateLabel(detail.state) }}
          </span>
        </header>
        <dl class="detail-fields">
          <div><dt>所属用户</dt><dd>
            <RouterLink v-if="detail.username" :to="{ path: '/admin/site-users', query: { q: detail.username } }" class="text-link" @click="showDetail = false">{{ detail.username }}</RouterLink>
            <span v-else class="mono">用户 #{{ detail.user_id }}</span>
          </dd></div>
          <div><dt>号码范围</dt><dd>{{ detail.all_numbers ? '全部号码' : `指定 ${detail.numbers.length} 个` }}</dd></div>
          <div><dt>请求次数</dt><dd class="mono">{{ formatInt(detail.request_count) }}</dd></div>
          <div><dt>创建时间</dt><dd class="mono">{{ detail.created_at ? dateTime(detail.created_at) : '—' }}</dd></div>
          <div><dt>最近使用</dt><dd class="mono">{{ detail.last_used_at ? dateTime(detail.last_used_at) : '尚未使用' }}</dd></div>
          <div v-if="detail.expires_at"><dt>到期时间</dt><dd class="mono">{{ dateTime(detail.expires_at) }}</dd></div>
          <div v-if="detail.revoked_at"><dt>撤销时间</dt><dd class="mono">{{ dateTime(detail.revoked_at) }}</dd></div>
        </dl>
        <section v-if="!detail.all_numbers && detail.numbers.length" class="detail-section" aria-label="指定号码">
          <h3>指定号码</h3>
          <ul class="detail-numbers" role="list">
            <li v-for="number in detail.numbers" :key="number.id">
              <RouterLink :to="`/admin/numbers/${number.id}`" class="mono text-link" @click="showDetail = false">{{ formatPhone(number.phone_display) }}</RouterLink>
              <span class="faint secondary">{{ number.label || '未标注' }} · {{ number.country_code }}</span>
            </li>
          </ul>
        </section>
        <div v-if="detail.state !== 'revoked'" class="key-actions detail-actions">
          <AppButton size="sm" variant="ghost" class="danger-action" :loading="revoking === detail.id" :disabled="busy" @click="confirmRevoke(detail)">撤销这个 Key</AppButton>
        </div>
      </div>
      <template #footer><AppButton variant="ghost" @click="showDetail = false">关闭</AppButton></template>
    </AppModal>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useDialog, useMessage } from '@/feedback'
import { useLatest } from '@/utils/useLatest'
import { useQueryFilters } from '@/utils/useQueryFilters'
import { RouterLink } from 'vue-router'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import AppModal from '@/components/AppModal.vue'
import DeskFilters from '@/components/admin/DeskFilters.vue'
import DeskState from '@/components/admin/DeskState.vue'
import ListSortBar from '@/components/admin/ListSortBar.vue'
import SortHeader from '@/components/admin/SortHeader.vue'
import Icon from '@/components/Icon.vue'
import { apiDelete, apiGet, ApiError } from '@/api/client'
import type { AdminApiKey, Paged } from '@/api/types'
import { csvFilename, downloadCsv } from '@/utils/csvExport'
import { formatInt, formatPhone } from '@/utils/format'
import { dateTime } from '@/utils/time'
import { useListSort } from '@/utils/useListSort'
import { nameSummary, runBulk, useSelection } from '@/utils/useSelection'

const message = useMessage()
const dialog = useDialog()
const rows = ref<AdminApiKey[]>([])
const total = ref(0)
const page = ref(1)
const size = 20
const state = ref('')
const q = ref('')
const appliedQuery = ref('')
const error = ref('')
const revoking = ref<number | null>(null)
const { selected, toggle: toggleSelect, clear: clearSelection, prune: pruneSelection, retainFailed } = useSelection()
const bulkBusy = ref(false)
const bulkProgress = ref('')
const busy = computed(() => bulkBusy.value || revoking.value !== null)
const showDetail = ref(false)
const detail = ref<AdminApiKey | null>(null)
const { loading, run } = useLatest(true)
useQueryFilters({ state, q: appliedQuery })
q.value = appliedQuery.value

const STATE_FILTERS = [
  { label: '全部', value: '' },
  { label: '未撤销', value: 'active' },
  { label: '已撤销', value: 'revoked' },
] as const
const pages = computed(() => Math.max(1, Math.ceil(total.value / size)))

// 服务端分页（20/页）：排序只作用于本页，UI 已标注「本页排序」。
const sort = useListSort(
  { name: 'asc', scope: 'desc', usage: 'desc', state: 'asc' },
  { name: 'Key 名称', scope: '号码范围', usage: '请求次数', state: '状态' },
)
const sortedRows = sort.sorted(rows, {
  name: (key) => key.name,
  scope: (key) => (key.all_numbers ? Number.MAX_SAFE_INTEGER : key.numbers.length),
  usage: (key) => key.request_count,
  state: (key) => stateLabel(key.state),
})

function exportCsv() {
  // 只导出前缀，与列表展示一致；完整 Key 前端从未持有。
  downloadCsv(csvFilename('api-keys'),
    ['Key 名称', '前缀', '用户', '号码范围', '请求次数', '状态', '创建时间', '最近使用', '到期时间'],
    sortedRows.value.map((key) => [
      key.name, key.prefix, key.username || `#${key.user_id}`,
      key.all_numbers ? '全部号码' : `指定 ${key.numbers.length} 个`,
      key.request_count, stateLabel(key.state), key.created_at, key.last_used_at, key.expires_at,
    ]))
  message.success(`已导出本页 ${sortedRows.value.length} 个 Key`)
}

function stateLabel(value: AdminApiKey['state']) {
  return value === 'active' ? '生效' : value === 'expired' ? '已过期' : '已撤销'
}
function errorText(err: unknown) {
  return err instanceof ApiError ? err.message : '请求失败，请稍后重试。'
}

async function load(target = 1) {
  error.value = ''
  await run(async (signal) => {
    const data = await apiGet<Paged<AdminApiKey>>('/admin/api-keys', {
      page: target, size, state: state.value || undefined, q: appliedQuery.value || undefined,
    }, { signal })
    rows.value = data.items
    total.value = data.total
    page.value = data.page
    pruneSelection(rows.value.filter((key) => key.state !== 'revoked').map((key) => key.id))
  }, (err) => { error.value = errorText(err) })
}

function applySearch() {
  if (busy.value) return
  appliedQuery.value = q.value.trim()
  void load(1)
}
function setState(value: string) {
  if (busy.value || value === state.value) return
  state.value = value
  void load(1)
}
function clearFilters() {
  if (busy.value) return
  q.value = ''
  appliedQuery.value = ''
  state.value = ''
  void load(1)
}
function openDetail(key: AdminApiKey) {
  detail.value = key
  showDetail.value = true
}

/** 撤销：乐观 patch 行（详情弹窗共用同一行对象），失败回滚。不可逆，无 undo。 */
async function revoke(key: AdminApiKey, quiet = false): Promise<boolean> {
  const row = rows.value.find((item) => item.id === key.id) ?? key
  const previous = { state: row.state, revoked_at: row.revoked_at }
  row.state = 'revoked'
  row.revoked_at = new Date().toISOString()
  try {
    await apiDelete(`/admin/api-keys/${key.id}`)
    selected.delete(key.id)
    if (!quiet) message.success('API Key 已撤销')
    return true
  } catch (err) {
    row.state = previous.state
    row.revoked_at = previous.revoked_at
    if (!quiet) message.error(errorText(err))
    return false
  }
}

function confirmRevoke(key: AdminApiKey) {
  if (busy.value) return
  dialog.warning({
    title: '撤销这个 API Key？',
    content: `${key.username || `用户 #${key.user_id}`} 的「${key.name}」会立即失效，正在使用它的 Agent 将收到 401。撤销后无法恢复。`,
    positiveText: '撤销 Key',
    negativeText: '取消',
    onPositiveClick: async () => {
      revoking.value = key.id
      try {
        await revoke(key)
      } finally {
        revoking.value = null
      }
    },
  })
}

function confirmBulkRevoke() {
  const targets = rows.value.filter((key) => selected.has(key.id) && key.state !== 'revoked')
  if (busy.value || !targets.length) return
  dialog.warning({
    title: `批量撤销 ${targets.length} 个 API Key？`,
    content: `将撤销：${nameSummary(targets.map((key) => `${key.username || `用户 #${key.user_id}`}「${key.name}」`))}。这些 Key 会立即失效，正在使用它们的 Agent 将收到 401。撤销后无法恢复。`,
    positiveText: `撤销 ${targets.length} 个`,
    negativeText: '保留 Key',
    onPositiveClick: () => { void bulkRevoke(targets) },
  })
}

async function bulkRevoke(targets: AdminApiKey[]) {
  if (busy.value || !targets.length) return
  bulkBusy.value = true
  try {
    const { ok, failed } = await runBulk(targets, (key) => revoke(key, true),
      (done, count) => { bulkProgress.value = `撤销中 ${done}/${count}` })
    retainFailed(failed.map((key) => key.id))
    if (failed.length) {
      message.warning(`已撤销 ${ok.length} 个，失败 ${failed.length} 个（${nameSummary(failed.map((key) => key.name), 3)}），失败项已保留选中`)
    } else message.success(`已批量撤销 ${ok.length} 个 API Key`)
  } finally {
    bulkProgress.value = ''
    bulkBusy.value = false
  }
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
.bulk-bar {
  display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 6px 14px;
  padding: 8px 12px; border: 1px solid var(--line-strong); border-radius: var(--r-md, 10px);
  background: var(--acc-soft); font-size: var(--fs-13, 13px);
}
.danger-action { color: var(--bad); }
.key-row.selected { background: var(--acc-soft); }
.key-title { display: flex; align-items: center; gap: 8px; min-width: 0; }
.row-check { display: inline-flex; align-items: center; min-height: 40px; padding-inline: 2px; cursor: pointer; }
.row-check input { width: 18px; height: 18px; accent-color: var(--acc); cursor: pointer; }
.key-link {
  display: inline-flex; align-items: center; gap: 4px; min-height: 40px; max-width: 100%;
  border: 0; padding: 0; background: none; color: var(--acc); cursor: pointer;
  text-align: start; font-weight: 700; font-size: var(--fs-16); line-height: 1.25; overflow-wrap: anywhere;
}
.key-link:hover { text-decoration: underline; text-underline-offset: 3px; }
.key-link svg { flex: none; }
.detail { display: grid; gap: 16px; min-width: 0; overflow-wrap: anywhere; }
.detail-title { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px 14px; flex-wrap: wrap; }
.detail-title h2 { font-size: var(--fs-21, 21px); margin: 3px 0; }
.detail-fields { display: grid; gap: 6px; margin: 0; }
.detail-fields > div { display: grid; grid-template-columns: minmax(0, 7em) minmax(0, 1fr); align-items: baseline; gap: 8px; }
.detail-fields dt { color: var(--ink-3); }
.detail-fields dd { min-width: 0; margin: 0; }
.detail-section { border-top: 1px solid var(--line); padding-top: 10px; }
.detail-section h3 { margin-bottom: 5px; font-size: var(--fs-14, 14px); }
.detail-numbers { display: grid; gap: 4px; margin: 0; padding: 0; list-style: none; }
.detail-numbers li { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 10px; }
.detail-actions { border-top: 1px solid var(--line); padding-top: 8px; justify-content: flex-start; }
.text-link { color: var(--acc); text-decoration: underline; text-underline-offset: 3px; display: inline-flex; align-items: center; min-height: 40px; }
.result-count { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 2px 12px; }
.sort-bar-wrap { display: none; }
@container (max-width: 820px) {
  .key-columns { display: none; }
  .sort-bar-wrap { display: block; }
  .key-row { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .key-identity { grid-column: 1 / -1; }
  .cell-label { position: static; width: auto; height: auto; overflow: visible; clip-path: none; color: var(--ink-3); font-size: var(--fs-12); }
}
@container (max-width: 440px) {
  .key-row { grid-template-columns: minmax(0, 1fr); }
  .search-form { flex: 1 0 100%; }
}
@media (pointer: coarse) { .key-actions .btn, .key-state :deep(.btn), .row-check, .key-link { min-height: 44px; } }
</style>

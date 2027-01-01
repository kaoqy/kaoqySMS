<template>
  <div class="audit-ledger">
    <section class="audit-sheet" aria-labelledby="audit-ledger-title" :aria-busy="loading">
      <header class="audit-head">
        <div>
          <p class="eyebrow">AUDIT TRAIL</p>
          <h2 id="audit-ledger-title" class="section-title">审计记录</h2>
        </div>
        <AppButton size="sm" variant="outline" :loading="loading" @click="load">
          <template #icon><Icon name="refresh" :size="15" /></template>刷新日志
        </AppButton>
      </header>
      <div class="audit-filters">
        <DeskFilters :model-value="category" :options="AUDIT_CATEGORIES" label="按日志分类筛选" @update:model-value="setCategory" />
        <AppInput v-model="query" icon="search" type="search" placeholder="搜索动作 / 操作者 / 对象 / IP" aria-label="搜索已加载的日志" class="audit-search" />
        <button v-if="query" type="button" class="btn btn-ghost btn-sm" @click="query = ''">清除搜索</button>
        <p v-if="!loading && !error" class="audit-count faint" role="status">
          显示 <strong class="mono">{{ visibleEntries.length }}</strong> / 已加载 <strong class="mono">{{ rows.length }}</strong> / 共 <strong class="mono">{{ total }}</strong> 条
          <template v-if="keyword"> · 匹配 <strong class="mono">{{ filtered.length }}</strong> 条</template>
          <template v-if="sort.state.value.key"> · 已加载内排序</template>
        </p>
        <AppButton size="sm" variant="ghost" :disabled="!filtered.length" @click="exportCsv">导出已筛选 CSV</AppButton>
      </div>

      <DeskState v-if="error" kind="error" title="无法读取审计日志" :hint="error">
        <template #action><AppButton size="sm" variant="outline" @click="load">重试</AppButton></template>
      </DeskState>
      <DeskState v-else-if="loading && !rows.length" kind="loading" icon="clock" title="正在读取日志…" />
      <DeskState v-else-if="!groups.length" :icon="keyword || category !== 'all' ? 'search' : 'timeline'" :title="keyword || category !== 'all' ? '没有匹配的日志' : '暂无审计记录'" :hint="keyword || category !== 'all' ? '筛选仅作用于已加载的日志。请更换分类/关键词，或加载更多继续找。' : '登录、下单、保存设置等后台操作会记录在这里。'">
        <template v-if="keyword || category !== 'all'" #action>
          <AppButton size="sm" variant="outline" @click="query = ''; setCategory('all')">清除筛选</AppButton>
          <AppButton v-if="hasMore" size="sm" variant="outline" :loading="loadingMore" @click="loadMore">
            加载更多继续找（已加载 {{ rows.length }} / 共 {{ total }}）
          </AppButton>
        </template>
      </DeskState>

      <template v-if="groups.length">
        <div class="sort-bar-wrap">
          <ListSortBar :options="sort.options.value" :state="sort.state.value" note="已加载内排序" @pick="sort.pick" @flip="sort.flip" />
        </div>
        <div class="event-columns eyebrow">
          <SortHeader label="时间" sort-key="time" :state="sort.state.value" @toggle="sort.toggle" />
          <SortHeader label="事件" sort-key="action" :state="sort.state.value" @toggle="sort.toggle" />
          <SortHeader label="操作者 / 对象" sort-key="actor" :state="sort.state.value" @toggle="sort.toggle" />
          <span>记录内容</span>
        </div>
        <section v-for="(group, index) in groups" :key="group.day" :aria-labelledby="`audit-day-${index}`">
          <header class="day-heading">
            <h3 :id="`audit-day-${index}`">{{ group.label }}</h3>
            <time v-if="/^\d{4}-\d{2}-\d{2}$/.test(group.day)" :datetime="group.day" class="faint mono">{{ group.day }}</time>
            <span class="faint day-count"><span class="mono">{{ group.rows.length }}</span> 条</span>
          </header>
          <ol class="events" role="list">
            <li v-for="entry in group.rows" :key="entry.row.id" class="event cv-row">
              <div class="event-time mono">
                <time v-if="entry.row.created_at" :datetime="entry.row.created_at" :title="fullTime(entry.row.created_at)">{{ clockTime(entry.row.created_at) }}</time>
                <span v-else class="faint">—</span>
              </div>
              <div class="event-action">
                <strong>{{ entry.label }}</strong>
                <p v-if="entry.label !== entry.row.action" class="faint mono event-key">{{ entry.row.action }}</p>
              </div>
              <div class="event-context">
                <span class="mobile-label faint">操作者</span> <strong>{{ entry.row.actor || '未知' }}</strong>
                <p v-if="entry.row.target_type || entry.row.target_id" class="faint event-target">
                  对象 <span class="mono">{{ entry.row.target_type }}<template v-if="entry.row.target_id"> {{ entry.row.target_id }}</template></span>
                </p>
                <p v-if="entry.row.ip" class="faint">IP <span class="mono">{{ entry.row.ip }}</span></p>
              </div>
              <div v-if="entry.chips.length || entry.payload" class="event-detail">
                <ul v-if="entry.chips.length" class="payload-chips" aria-label="记录摘要">
                  <li v-for="chip in entry.chips" :key="chip.key">
                    <span class="chip-label">{{ chip.label }}</span>
                    <span class="mono">{{ chip.value }}</span>
                  </li>
                </ul>
                <details v-if="entry.payload" class="event-payload">
                  <summary>原始记录</summary>
                  <pre class="mono" tabindex="0" aria-label="附加记录内容">{{ entry.payload }}</pre>
                </details>
              </div>
              <span v-else class="faint empty-payload">无附加内容</span>
            </li>
          </ol>
        </section>
        <div v-if="visibleEntries.length < filtered.length || hasMore" class="audit-more">
          <AppButton v-if="visibleEntries.length < filtered.length" size="sm" variant="outline" @click="showMore">
            显示更多（已显示 {{ visibleEntries.length }} / 匹配 {{ filtered.length }}）
          </AppButton>
          <AppButton v-else size="sm" variant="outline" :loading="loadingMore" :disabled="loading" @click="loadMore">
            加载更多日志（已加载 {{ rows.length }} / 共 {{ total }}）
          </AppButton>
        </div>
      </template>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useMessage } from '@/feedback'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import DeskFilters from '@/components/admin/DeskFilters.vue'
import DeskState from '@/components/admin/DeskState.vue'
import ListSortBar from '@/components/admin/ListSortBar.vue'
import SortHeader from '@/components/admin/SortHeader.vue'
import { auditActionLabel } from '@/components/admin/auditLabels'
import Icon from '@/components/Icon.vue'
import { apiGet, ApiError } from '@/api/client'
import type { AuditLog, Paged } from '@/api/types'
import { AUDIT_CATEGORIES, auditCategory, summarizePayload, type AuditCategory, type PayloadChip } from '@/utils/auditSummary'
import { csvFilename, downloadCsv } from '@/utils/csvExport'
import { expiryTimestamp } from '@/utils/expiry'
import { appendUnique, hasNextPage, nextVisibleCount, RENDER_BATCH } from '@/utils/sortRows'
import { clockTime, dayKey, dayLabel, fullTime } from '@/utils/time'
import { useListSort } from '@/utils/useListSort'

interface Entry {
  row: AuditLog
  label: string
  payload: string
  chips: PayloadChip[]
}
interface Group {
  day: string
  label: string
  rows: Entry[]
}

const message = useMessage()
const rows = ref<AuditLog[]>([])
const total = ref(0)
const page = ref(1)
const loading = ref(true)
const loadingMore = ref(false)
const error = ref('')
const query = ref('')
const category = ref<AuditCategory>('all')
function setCategory(value: string) {
  category.value = value as AuditCategory
  visibleCount.value = RENDER_BATCH
}
const keyword = computed(() => query.value.trim().toLowerCase())
const hasMore = computed(() => hasNextPage(rows.value.length, total.value))
let listVersion = 0

function payloadText(payload: unknown): string {
  if (payload === null || payload === undefined) return ''
  if (typeof payload === 'string') return payload
  try {
    return JSON.stringify(payload, null, 2) ?? ''
  } catch {
    return ''
  }
}

const entries = computed<Entry[]>(() => rows.value.map((row) => ({
  row,
  label: auditActionLabel(row.action),
  payload: payloadText(row.payload),
  chips: summarizePayload(row.payload),
})))

const filtered = computed(() => {
  const q = keyword.value
  return entries.value.filter(({ row, label }) => {
    if (category.value !== 'all' && auditCategory(row.action) !== category.value) return false
    if (!q) return true
    return [label, row.action, row.actor, row.ip, row.target_type, row.target_id]
      .some((value) => String(value ?? '').toLowerCase().includes(q))
  })
})

// 排序只作用于已加载且已筛选的行；先排序再按天分组，分组顺序随排序方向。
const sort = useListSort(
  { time: 'desc', action: 'asc', actor: 'asc' },
  { time: '时间', action: '事件', actor: '操作者' },
)
const sortedFiltered = sort.sorted(filtered, {
  time: (entry) => expiryTimestamp(entry.row.created_at),
  action: (entry) => entry.label,
  actor: (entry) => entry.row.actor,
})
const visibleCount = ref(RENDER_BATCH)
const visibleEntries = computed(() => sortedFiltered.value.slice(0, visibleCount.value))
watch(keyword, () => { visibleCount.value = RENDER_BATCH })

const groups = computed<Group[]>(() => {
  // 按事件/操作者排序时平铺展示：继续按天分组会让排序只在天内生效，与点击预期不符。
  const key = sort.state.value.key
  if (key && key !== 'time' && visibleEntries.value.length) {
    return [{ day: '全部', label: key === 'action' ? '按事件排序' : '按操作者排序', rows: visibleEntries.value }]
  }
  const map = new Map<string, Group>()
  for (const entry of visibleEntries.value) {
    const day = dayKey(entry.row.created_at)
    const group = map.get(day)
    if (group) group.rows.push(entry)
    else map.set(day, { day, label: dayLabel(entry.row.created_at), rows: [entry] })
  }
  return Array.from(map.values())
})

async function load() {
  const version = ++listVersion
  loading.value = true
  error.value = ''
  visibleCount.value = RENDER_BATCH
  try {
    const data = await apiGet<Paged<AuditLog>>('/admin/audit-logs', { page: 1, size: 100 })
    if (listVersion !== version) return
    rows.value = data.items
    total.value = data.total
    page.value = data.page
  } catch (err) {
    if (listVersion === version) error.value = err instanceof ApiError ? err.message : '加载日志失败'
  } finally {
    if (listVersion === version) loading.value = false
  }
}

async function loadMore() {
  if (loading.value || loadingMore.value || !hasMore.value) return
  const version = ++listVersion
  loadingMore.value = true
  try {
    const data = await apiGet<Paged<AuditLog>>('/admin/audit-logs', { page: page.value + 1, size: 100 })
    if (listVersion !== version) return
    rows.value = appendUnique(rows.value, data.items, (row) => row.id)
    total.value = data.total
    page.value = data.page
    visibleCount.value = nextVisibleCount(visibleCount.value, filtered.value.length)
  } catch (err) {
    if (listVersion === version) message.error(err instanceof ApiError ? err.message : '加载更多日志失败')
  } finally {
    loadingMore.value = false
  }
}

function showMore() {
  visibleCount.value = nextVisibleCount(visibleCount.value, filtered.value.length)
}

function exportCsv() {
  // 不导出 payload 详情：可能含请求参数等敏感内容，导出只带审计索引字段。
  downloadCsv(csvFilename('audit-logs'),
    ['时间', '事件', '动作', '操作者', '对象类型', '对象 ID', 'IP'],
    sortedFiltered.value.map(({ row, label }) => [
      row.created_at, label, row.action, row.actor, row.target_type, row.target_id, row.ip,
    ]))
  message.success(`已导出已筛选的 ${sortedFiltered.value.length} 条日志`)
}

onMounted(load)
</script>

<style scoped>
.audit-ledger { min-width: 0; container-type: inline-size; }
.audit-sheet {
  --audit-pad: clamp(14px, 2vw, 24px);
  --event-columns: minmax(0, .67fr) minmax(0, 1.45fr) minmax(0, 1.45fr) minmax(0, .85fr);
  min-width: 0; background: var(--surface);
  border: 1px solid var(--line); border-radius: var(--r-lg, 12px);
}
.audit-head, .audit-filters, .day-heading {
  display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap;
  gap: 6px 12px; padding-inline: var(--audit-pad); border-bottom: 1px solid var(--line);
}
.audit-head { padding-block: 15px; }
.audit-head h2 { margin-top: 3px; }
.audit-filters { padding-block: 10px; justify-content: flex-start; }
.audit-search { flex: 0 1 300px; min-width: 0; }
.audit-count { margin-inline-start: auto; font-size: var(--fs-12, 12px); }
.sort-bar-wrap { display: none; padding: 8px var(--audit-pad); border-bottom: 1px solid var(--line); }
.audit-more { display: flex; justify-content: center; padding: 12px var(--audit-pad); border-top: 1px solid var(--line); }
.event-columns, .event { display: grid; grid-template-columns: var(--event-columns); align-items: start; gap: 5px 14px; min-width: 0; padding-inline: var(--audit-pad); }
.event-columns { padding-block: 8px; border-bottom: 1px solid var(--line); }
.day-heading { justify-content: flex-start; background: var(--bg); padding-block: 7px; font-size: var(--fs-12, 12px); }
.day-heading h3 { font-weight: 700; font-size: var(--fs-13, 13px); }
.day-count { margin-inline-start: auto; }
.event { padding-block: 12px; overflow-wrap: anywhere; }
.event + .event { border-top: 1px solid var(--line); }
.audit-sheet section + section .day-heading { border-top: 1px solid var(--line); }
.event-key, .event-time, .event-context, .empty-payload, .event-payload summary { font-size: var(--fs-13, 13px); }
.event-action strong { color: var(--ink-1); }
.event-context strong { font-weight: 600; }
.mobile-label { display: none; }
.event-detail { min-width: 0; display: grid; gap: 2px; justify-items: start; }
.payload-chips { display: flex; flex-wrap: wrap; gap: 4px 6px; margin: 0; padding: 0; list-style: none; }
.payload-chips li {
  display: inline-flex; align-items: baseline; gap: 5px; max-width: 100%;
  padding: 2px 8px; border: 1px solid var(--line); border-radius: 999px;
  background: var(--bg); font-size: var(--fs-12, 12px); overflow-wrap: anywhere;
}
.chip-label { color: var(--ink-3); flex: none; }
.event-payload { min-width: 0; }
.event-payload summary { cursor: pointer; width: fit-content; min-height: 40px; align-content: center; color: var(--acc); }
.event-payload[open] { grid-column: 1 / -1; margin-top: 2px; }
.event-payload pre {
  padding: 10px 12px; margin: 6px 0 0; min-width: 0;
  max-block-size: 17rem; overflow: auto;
  white-space: pre-wrap; overflow-wrap: anywhere;
  background: var(--bg); border: 1px solid var(--line); border-radius: var(--r-sm, 8px);
  font-size: var(--fs-12, 12px);
}

@container (max-width: 630px) {
  .event-columns { display: none; }
  .sort-bar-wrap { display: block; }
  .audit-sheet { --event-columns: minmax(0, 1fr) auto; }
  .event-time { grid-area: 1 / 2; text-align: end; }
  .event-action { grid-area: 1 / 1; }
  .event-context, .event-payload, .empty-payload { grid-column: 1 / -1; }
  .mobile-label { display: inline; }
  .audit-count { margin-inline-start: 0; }
}
@container (max-width: 440px) { .audit-search { flex: 1 0 100%; } }
@media (pointer: coarse) { .event-payload summary { min-height: 44px; align-content: center; } }
</style>

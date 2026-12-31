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
        <AppInput v-model="query" icon="search" type="search" placeholder="搜索动作 / 操作者 / 对象 / IP" aria-label="搜索已加载的日志" class="audit-search" />
        <button v-if="query" type="button" class="btn btn-ghost btn-sm" @click="query = ''">清除搜索</button>
        <p v-if="!loading && !error" class="audit-count faint" role="status">
          已加载 <strong class="mono">{{ rows.length }}</strong> / <strong class="mono">{{ total }}</strong> 条
          <template v-if="keyword"> · 匹配 <strong class="mono">{{ filtered.length }}</strong> 条</template>
        </p>
      </div>

      <DeskState v-if="error" kind="error" title="无法读取审计日志" :hint="error">
        <template #action><AppButton size="sm" variant="outline" @click="load">重试</AppButton></template>
      </DeskState>
      <DeskState v-else-if="loading && !rows.length" kind="loading" icon="clock" title="正在读取日志…" />
      <DeskState v-else-if="!groups.length" :icon="keyword ? 'search' : 'timeline'" :title="keyword ? '没有匹配的日志' : '暂无审计记录'" :hint="keyword ? '关键词仅匹配已加载的日志。请更换搜索内容或清除搜索。' : '登录、下单、保存设置等后台操作会记录在这里。'">
        <template v-if="keyword" #action><AppButton size="sm" variant="outline" @click="query = ''">清除搜索</AppButton></template>
      </DeskState>

      <template v-if="groups.length">
        <div class="event-columns eyebrow" aria-hidden="true"><span>时间</span><span>事件</span><span>操作者 / 对象</span><span>记录内容</span></div>
        <section v-for="(group, index) in groups" :key="group.day" :aria-labelledby="`audit-day-${index}`">
          <header class="day-heading">
            <h3 :id="`audit-day-${index}`">{{ group.label }}</h3>
            <time v-if="group.day !== '未知日期'" :datetime="group.day" class="faint mono">{{ group.day }}</time>
            <span class="faint day-count"><span class="mono">{{ group.rows.length }}</span> 条</span>
          </header>
          <ol class="events" role="list">
            <li v-for="entry in group.rows" :key="entry.row.id" class="event">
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
              <details v-if="entry.payload" class="event-payload">
                <summary>查看详情</summary>
                <pre class="mono" tabindex="0" aria-label="附加记录内容">{{ entry.payload }}</pre>
              </details>
              <span v-else class="faint empty-payload">无附加内容</span>
            </li>
          </ol>
        </section>
      </template>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import DeskState from '@/components/admin/DeskState.vue'
import { auditActionLabel } from '@/components/admin/auditLabels'
import Icon from '@/components/Icon.vue'
import { apiGet, ApiError } from '@/api/client'
import type { AuditLog, Paged } from '@/api/types'
import { clockTime, dayKey, dayLabel, fullTime } from '@/utils/time'

interface Entry {
  row: AuditLog
  label: string
  payload: string
}
interface Group {
  day: string
  label: string
  rows: Entry[]
}

const rows = ref<AuditLog[]>([])
const total = ref(0)
const loading = ref(true)
const error = ref('')
const query = ref('')
const keyword = computed(() => query.value.trim().toLowerCase())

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
})))

const filtered = computed(() => {
  const q = keyword.value
  if (!q) return entries.value
  return entries.value.filter(({ row, label }) => [label, row.action, row.actor, row.ip, row.target_type, row.target_id]
    .some((value) => String(value ?? '').toLowerCase().includes(q)))
})

const groups = computed<Group[]>(() => {
  const map = new Map<string, Group>()
  for (const entry of filtered.value) {
    const day = dayKey(entry.row.created_at)
    const group = map.get(day)
    if (group) group.rows.push(entry)
    else map.set(day, { day, label: dayLabel(entry.row.created_at), rows: [entry] })
  }
  return Array.from(map.values())
})

async function load() {
  loading.value = true
  error.value = ''
  try {
    const data = await apiGet<Paged<AuditLog>>('/admin/audit-logs', { page: 1, size: 100 })
    rows.value = data.items
    total.value = data.total
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : '加载日志失败'
  } finally {
    loading.value = false
  }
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

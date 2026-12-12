<template>
  <div class="logs">
    <div class="toolbar">
      <div class="toolbar-left">
        <AppInput
          v-model="query"
          icon="search"
          size="sm"
          placeholder="搜索动作 / 操作者 / IP"
          aria-label="搜索日志"
          class="search"
        />
        <span class="faint total">
          共 <strong class="mono">{{ total }}</strong> 条
          <template v-if="query"> · 匹配 <strong class="mono">{{ filtered.length }}</strong></template>
        </span>
      </div>
      <AppButton size="sm" variant="ghost" :loading="loading" @click="load">
        <template #icon><Icon name="refresh" :size="14" /></template>
        刷新
      </AppButton>
    </div>

    <div v-if="error" class="notice bad" role="alert">
      <Icon name="alert" :size="15" />
      <span>{{ error }}</span>
      <button type="button" class="btn btn-sm btn-outline" @click="load">重试</button>
    </div>

    <div v-if="loading && rows.length === 0" class="card timeline-card" aria-busy="true">
      <div v-for="i in 6" :key="i" class="sk-entry">
        <div class="sk" style="height: 9px; width: 9px; border-radius: 50%" />
        <div class="sk-entry-body">
          <div class="sk" style="height: 11px; width: 130px" />
          <div class="sk" style="height: 10px; width: 220px; margin-top: 8px" />
        </div>
      </div>
    </div>

    <EmptyState
      v-else-if="groups.length === 0"
      icon="timeline"
      :title="query ? '没有匹配的日志' : '暂无日志'"
      :hint="
        query
          ? `没有找到包含「${query}」的记录，换个关键词试试。`
          : '后台的登录、注册、下单、改设置等操作都会记录在这里。'
      "
    >
      <template v-if="query" #action>
        <button type="button" class="btn btn-outline btn-sm" @click="query = ''">清除搜索</button>
      </template>
    </EmptyState>

    <div v-else class="card timeline-card">
      <section v-for="g in groups" :key="g.day" class="group">
        <header class="day">
          <span class="day-label">{{ g.label }}</span>
          <span class="faint mono">{{ g.day }}</span>
          <span class="day-count faint">{{ g.rows.length }} 条</span>
        </header>

        <ol class="entries">
          <li
            v-for="row in g.rows"
            :key="row.id"
            class="entry"
            :class="`tone-${tone(row.action)}`"
          >
            <span class="dot" aria-hidden="true" />
            <div class="entry-body">
              <div class="entry-head">
                <span class="action mono">{{ row.action }}</span>
                <time class="faint mono">{{ clockTime(row.created_at) }}</time>
              </div>
              <div class="entry-meta">
                <span class="actor">{{ row.actor }}</span>
                <span v-if="row.target_type" class="faint">
                  {{ row.target_type }}<template v-if="row.target_id"> {{ row.target_id }}</template>
                </span>
                <span v-if="row.ip" class="faint mono">{{ row.ip }}</span>
              </div>
              <details v-if="payloadText(row.payload)" class="payload">
                <summary>payload</summary>
                <pre class="mono">{{ payloadText(row.payload) }}</pre>
              </details>
            </div>
          </li>
        </ol>
      </section>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import EmptyState from '@/components/EmptyState.vue'
import Icon from '@/components/Icon.vue'
import { apiGet, ApiError } from '@/api/client'
import type { AuditLog } from '@/api/types'
import type { Tone } from '@/utils/labels'
import { clockTime, dayKey, dayLabel } from '@/utils/time'

interface Group {
  day: string
  label: string
  rows: AuditLog[]
}

const rows = ref<AuditLog[]>([])
const total = ref(0)
const loading = ref(false)
const error = ref('')
const query = ref('')

const filtered = computed(() => {
  const q = query.value.trim().toLowerCase()
  if (!q) return rows.value
  return rows.value.filter((r) => {
    return (
      r.action.toLowerCase().includes(q) ||
      r.actor.toLowerCase().includes(q) ||
      (r.ip ?? '').toLowerCase().includes(q) ||
      (r.target_type ?? '').toLowerCase().includes(q) ||
      String(r.target_id ?? '').toLowerCase().includes(q)
    )
  })
})

const groups = computed<Group[]>(() => {
  const map = new Map<string, AuditLog[]>()
  for (const row of filtered.value) {
    const key = dayKey(row.created_at)
    const list = map.get(key)
    if (list) list.push(row)
    else map.set(key, [row])
  }
  return Array.from(map.entries()).map(([day, list]) => ({
    day,
    label: dayLabel(list[0].created_at),
    rows: list,
  }))
})

function tone(action: string): Tone {
  const a = action.toLowerCase()
  if (a.includes('delete') || a.includes('remove') || a.includes('cancel') || a.includes('fail')) {
    return 'bad'
  }
  if (a.includes('login') || a.includes('auth') || a.includes('logout')) return 'brand'
  if (
    a.includes('create') ||
    a.includes('register') ||
    a.includes('add') ||
    a.includes('paid') ||
    a.includes('publish')
  ) {
    return 'ok'
  }
  if (a.includes('update') || a.includes('patch') || a.includes('setting') || a.includes('edit')) {
    return 'warn'
  }
  return 'mute'
}

function payloadText(payload: unknown): string {
  if (payload === null || payload === undefined) return ''
  if (typeof payload === 'string') return payload
  try {
    return JSON.stringify(payload, null, 2)
  } catch {
    return ''
  }
}

async function load() {
  if (loading.value) return
  loading.value = true
  error.value = ''
  try {
    const data = await apiGet<{ items: AuditLog[]; total: number }>('/admin/audit-logs', {
      page: 1,
      size: 100,
    })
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
.logs {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
}

.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-3);
  flex-wrap: wrap;
}

.toolbar-left {
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  flex-wrap: wrap;
  min-width: 0;
}

.search {
  width: 220px;
}

.total {
  font-size: var(--fs-11);
}

.total strong {
  color: var(--ink-1);
  font-size: var(--fs-12);
}

.timeline-card {
  padding: 18px 20px 8px;
}

.sk-entry {
  display: flex;
  gap: var(--sp-3);
  padding: 10px 0;
}

.sk-entry-body {
  flex: 1;
}

/* ---------- groups ---------- */

.group + .group {
  margin-top: 6px;
}

.day {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  padding: 8px 0 10px;
  border-bottom: 1px solid var(--line);
}

.day-label {
  font-size: var(--fs-12);
  font-weight: var(--fw-bold);
  letter-spacing: 0.02em;
  color: var(--ink-2);
}

.day-count {
  font-size: var(--fs-10);
  margin-left: auto;
}

.entries {
  position: relative;
}

/* ---------- entry ---------- */

.entry {
  position: relative;
  padding: 8px 0 18px 22px;
}

.entry::before {
  content: '';
  position: absolute;
  left: 4px;
  top: 22px;
  bottom: 0;
  width: 1px;
  background: var(--line);
}

.entry:last-child::before {
  display: none;
}

.dot {
  position: absolute;
  left: 0;
  top: 11px;
  width: 9px;
  height: 9px;
  border-radius: 50%;
  background: var(--surface);
  border: 2px solid var(--ink-3);
}

.tone-brand .dot {
  border-color: var(--acc-1);
  box-shadow: 0 0 8px -2px var(--acc-1);
}

.tone-ok .dot {
  border-color: var(--ok);
}

.tone-warn .dot {
  border-color: var(--warn);
}

.tone-bad .dot {
  border-color: var(--bad);
}

.entry-body {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}

.entry-head {
  display: flex;
  align-items: baseline;
  gap: var(--sp-2);
  flex-wrap: wrap;
}

.action {
  font-size: var(--fs-12);
  font-weight: var(--fw-semibold);
  color: var(--ink-1);
  letter-spacing: 0.01em;
  word-break: break-word;
}

.tone-bad .action {
  color: var(--bad);
}

.tone-ok .action {
  color: var(--ok);
}

.entry-head time {
  font-size: var(--fs-10);
}

.entry-meta {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  flex-wrap: wrap;
  font-size: var(--fs-11);
  color: var(--ink-3);
}

.actor {
  color: var(--ink-2);
  font-weight: var(--fw-semibold);
}

.payload {
  margin-top: 5px;
}

.payload summary {
  font-size: var(--fs-10);
  color: var(--ink-3);
  cursor: pointer;
  width: fit-content;
  transition: color var(--t);
}

.payload summary:hover {
  color: var(--acc);
}

.payload pre {
  margin: 6px 0 0;
  padding: 10px 12px;
  border-radius: var(--r-xs);
  background: var(--glass-bg-2);
  border: 1px solid var(--line);
  font-size: var(--fs-10);
  line-height: var(--lh-base);
  color: var(--ink-2);
  max-height: 200px;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-all;
}

@media (max-width: 560px) {
  .search {
    width: 100%;
  }

  .toolbar-left {
    width: 100%;
  }

  .timeline-card {
    padding: 14px 14px 4px;
  }
}
</style>
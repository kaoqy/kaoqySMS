<template>
  <div>
    <div class="spread toolbar">
      <span class="muted">{{ total }} 条记录</span>
      <n-button size="small" quaternary @click="load">刷新</n-button>
    </div>
    <n-card size="small">
      <n-table :bordered="false" :single-line="false" size="small">
        <thead>
          <tr><th>时间</th><th>操作者</th><th>动作</th><th>对象</th><th>IP</th></tr>
        </thead>
        <tbody>
          <tr v-for="row in rows" :key="row.id">
            <td class="muted small">{{ shortTime(row.created_at) }}</td>
            <td class="small">{{ row.actor }}</td>
            <td class="mono small">{{ row.action }}</td>
            <td class="muted small">
              {{ row.target_type ?? '' }} {{ row.target_id ?? '' }}
            </td>
            <td class="muted small">{{ row.ip ?? '' }}</td>
          </tr>
          <tr v-if="rows.length === 0">
            <td colspan="5" class="muted center">暂无日志</td>
          </tr>
        </tbody>
      </n-table>
    </n-card>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { NButton, NCard, NTable, useMessage } from 'naive-ui'
import { apiGet } from '@/api/client'
import { shortTime } from '@/utils/time'

interface LogRow {
  id: number
  actor: string
  action: string
  target_type: string | null
  target_id: string | null
  ip: string | null
  created_at: string | null
}

const message = useMessage()
const rows = ref<LogRow[]>([])
const total = ref(0)

async function load() {
  try {
    const data = await apiGet<{ items: LogRow[]; total: number }>('/admin/audit-logs',
      { page: 1, size: 100 })
    rows.value = data.items
    total.value = data.total
  } catch {
    message.error('加载日志失败')
  }
}

onMounted(load)
</script>

<style scoped>
.toolbar { padding: 4px 0 12px; }
.small { font-size: 12px; }
.center { text-align: center; }
</style>

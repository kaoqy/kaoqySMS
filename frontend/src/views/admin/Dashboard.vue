<template>
  <div>
    <div class="cards">
      <n-card v-for="c in cards" :key="c.label" size="small">
        <div class="muted label">{{ c.label }}</div>
        <div class="value">{{ c.value }}</div>
      </n-card>
    </div>

    <n-card size="small" title="调度任务" class="mt">
      <div v-if="jobs.length === 0" class="muted">调度器未启动</div>
      <div v-for="j in jobs" :key="j.id" class="spread job">
        <span class="mono">{{ j.id }}</span>
        <span class="muted">{{ j.next_run ? shortTime(j.next_run) : '--' }}</span>
      </div>
    </n-card>

    <n-card size="small" title="快捷操作" class="mt">
      <div class="row wrap">
        <n-button size="small" type="primary" tag="a" href="/admin/orders/new">去选号下单</n-button>
        <n-button size="small" tag="a" href="/admin/accounts">账号池</n-button>
        <n-button size="small" tag="a" href="/admin/numbers">我的号码</n-button>
        <n-button size="small" @click="runJob('sms_poller')">立即抓短信</n-button>
      </div>
    </n-card>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { NButton, NCard, useMessage } from 'naive-ui'
import { apiGet, apiPost } from '@/api/client'
import type { Stats } from '@/api/types'
import { shortTime } from '@/utils/time'

const message = useMessage()
const stats = ref<Stats | null>(null)
const jobs = ref<{ id: string; next_run: string | null }[]>([])

const cards = computed(() => [
  { label: '账号', value: `${stats.value?.accounts_active ?? 0} / ${stats.value?.accounts ?? 0}` },
  { label: '生效号码', value: `${stats.value?.numbers_active ?? 0} / ${stats.value?.numbers ?? 0}` },
  { label: '公开号码', value: stats.value?.numbers_public ?? 0 },
  { label: '短信总数', value: stats.value?.sms ?? 0 },
  { label: '订单 / 已付', value: `${stats.value?.orders ?? 0} / ${stats.value?.orders_paid ?? 0}` },
  { label: '支付成功率', value: `${Math.round((stats.value?.pay_success_rate ?? 0) * 100)}%` },
])

async function load() {
  try {
    stats.value = await apiGet<Stats>('/admin/stats')
    const data = await apiGet<{ items: { id: string; next_run: string | null }[] }>('/admin/jobs')
    jobs.value = data.items
  } catch {
    message.error('加载统计失败')
  }
}

async function runJob(id: string) {
  try {
    await apiPost(`/admin/jobs/${id}/run`)
    message.success('已触发')
  } catch {
    message.error('触发失败')
  }
}

onMounted(load)
</script>

<style scoped>
.cards { display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; }
@media (min-width: 900px) { .cards { grid-template-columns: repeat(3, 1fr); } }
.label { font-size: 12px; }
.value { font-size: 22px; font-weight: 700; margin-top: 4px; }
.mt { margin-top: 14px; }
.job { padding: 6px 0; border-bottom: 1px solid var(--line); }
.wrap { flex-wrap: wrap; }
</style>

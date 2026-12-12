<template>
  <div class="dash">
    <section class="stats" aria-label="概览统计">
      <template v-if="!stats">
        <div v-for="i in 6" :key="i" class="stat-sk card">
          <div class="sk" style="width: 26px; height: 26px; border-radius: 6px" />
          <div class="stat-sk-body">
            <div class="sk" style="height: 10px; width: 48px" />
            <div class="sk" style="height: 20px; width: 70px; margin-top: 8px" />
          </div>
        </div>
      </template>
      <template v-else>
        <StatCard v-for="c in cards" :key="c.label" v-bind="c" />
      </template>
    </section>

    <div class="cols">
      <section class="card panel jobs" aria-label="调度任务">
        <header class="panel-head">
          <div class="panel-titles">
            <h2>调度任务</h2>
            <p>后台定时器下一次运行时间</p>
          </div>
          <button type="button" class="btn btn-ghost btn-sm" :disabled="loading" @click="load">
            <Icon name="refresh" :size="14" />
            刷新
          </button>
        </header>

        <div v-if="loading && jobs.length === 0" class="jobs-list" aria-busy="true">
          <div v-for="i in 4" :key="i" class="sk" style="height: 46px" />
        </div>

        <EmptyState
          v-else-if="jobs.length === 0"
          icon="server"
          title="调度器未启动"
          hint="没有可运行的定时任务。短信轮询与订单轮询会在后台服务启动后自动注册。"
        />

        <ul v-else class="jobs-list">
          <li v-for="j in jobs" :key="j.id" class="job">
            <span class="job-ico" aria-hidden="true"><Icon name="server" :size="15" /></span>
            <span class="job-id mono">{{ j.id }}</span>
            <span class="job-next">{{ j.next_run ? relativeTime(j.next_run) : '未调度' }}</span>
            <span class="job-abs mono faint">{{ j.next_run ? shortTime(j.next_run) : '--' }}</span>
            <AppButton size="sm" variant="ghost" :loading="running === j.id" @click="runJob(j.id)">
              立即运行
            </AppButton>
          </li>
        </ul>
      </section>

      <aside class="side">
        <section class="card panel rate" aria-label="支付成功率">
          <RingGauge :value="rate" :size="88" :stroke="6" :tone="rateTone">
            <div class="rate-num">
              <AnimatedNumber :value="ratePct" />
              <span class="pct">%</span>
            </div>
          </RingGauge>
          <div class="rate-txt">
            <h3>支付成功率</h3>
            <p>
              <span class="mono">{{ stats?.orders_paid ?? 0 }}</span> / {{ stats?.orders ?? 0 }}
              笔订单已支付
            </p>
          </div>
        </section>

        <section class="card panel quick" aria-label="快捷操作">
          <header class="panel-head">
            <div class="panel-titles">
              <h2>快捷操作</h2>
            </div>
          </header>
          <ul class="quick-list">
            <li v-for="a in actions" :key="a.to">
              <RouterLink :to="a.to" class="quick-item">
                <span class="quick-ico"><Icon :name="a.icon" :size="15" /></span>
                <span class="quick-txt">
                  <strong>{{ a.label }}</strong>
                  <span class="faint">{{ a.desc }}</span>
                </span>
                <Icon name="chevronRight" :size="14" class="quick-go" />
              </RouterLink>
            </li>
          </ul>
          <div class="quick-foot">
            <button
              type="button"
              class="btn btn-outline btn-sm btn-block"
              :disabled="running === 'sms_poller'"
              @click="runJob('sms_poller')"
            >
              <span v-if="running === 'sms_poller'" class="spin" aria-hidden="true" />
              <Icon v-else name="zap" :size="14" />
              立即抓取短信
            </button>
          </div>
        </section>
      </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import AppButton from '@/components/AppButton.vue'
import AnimatedNumber from '@/components/AnimatedNumber.vue'
import EmptyState from '@/components/EmptyState.vue'
import Icon from '@/components/Icon.vue'
import RingGauge from '@/components/RingGauge.vue'
import StatCard from '@/components/StatCard.vue'
import type { IconName } from '@/components/icons'
import { apiGet, apiPost, ApiError } from '@/api/client'
import type { JobRow, Stats } from '@/api/types'
import type { Tone } from '@/utils/labels'
import { relativeTime, shortTime } from '@/utils/time'
import { useMessage } from 'naive-ui'

interface StatDef {
  icon: IconName
  label: string
  value: number
  total: number | null
  hint: string
  tone: Tone
}

const message = useMessage()
const stats = ref<Stats | null>(null)
const jobs = ref<JobRow[]>([])
const loading = ref(false)
const running = ref<string | null>(null)

const cards = computed<StatDef[]>(() => {
  const s = stats.value
  return [
    {
      icon: 'users',
      label: '账号',
      value: s?.accounts_active ?? 0,
      total: s?.accounts ?? 0,
      hint: '活跃 / 总数',
      tone: 'brand',
    },
    {
      icon: 'phone',
      label: '号码',
      value: s?.numbers_active ?? 0,
      total: s?.numbers ?? 0,
      hint: '生效 / 总数',
      tone: 'ok',
    },
    {
      icon: 'globe',
      label: '公开号码',
      value: s?.numbers_public ?? 0,
      total: null,
      hint: '前台可见',
      tone: 'info',
    },
    {
      icon: 'message',
      label: '短信',
      value: s?.sms ?? 0,
      total: null,
      hint: '累计接收',
      tone: 'brand',
    },
    {
      icon: 'receipt',
      label: '订单',
      value: s?.orders_paid ?? 0,
      total: s?.orders ?? 0,
      hint: '已付 / 总数',
      tone: 'warn',
    },
    {
      icon: 'trend',
      label: '支付成功率',
      value: Math.round((s?.pay_success_rate ?? 0) * 100),
      total: null,
      hint: '近全部订单',
      tone: 'ok',
    },
  ]
})

const rate = computed(() => Math.min(1, Math.max(0, stats.value?.pay_success_rate ?? 0)))
const ratePct = computed(() => Math.round(rate.value * 100))
const rateTone = computed<Tone>(() => {
  if (rate.value >= 0.8) return 'ok'
  if (rate.value >= 0.5) return 'warn'
  return 'bad'
})

const actions = computed<{ to: string; label: string; desc: string; icon: IconName }[]>(() => [
  { to: '/admin/orders/new', label: '选号下单', desc: '拉取号码并生成支付链接', icon: 'wallet' },
  { to: '/admin/accounts', label: '账号池', desc: '注册、重登与状态维护', icon: 'users' },
  { to: '/admin/numbers', label: '我的号码', desc: '查看短信与公开开关', icon: 'phone' },
  { to: '/admin/orders', label: '订单', desc: '跟踪支付状态', icon: 'receipt' },
])

async function load() {
  if (loading.value) return
  loading.value = true
  try {
    const [s, j] = await Promise.all([
      apiGet<Stats>('/admin/stats'),
      apiGet<{ items: JobRow[] }>('/admin/jobs'),
    ])
    stats.value = s
    jobs.value = j.items
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '加载统计失败')
  } finally {
    loading.value = false
  }
}

async function runJob(id: string) {
  if (running.value) return
  running.value = id
  try {
    await apiPost(`/admin/jobs/${id}/run`)
    message.success(`已触发 ${id}`)
    await load()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '触发失败')
  } finally {
    running.value = null
  }
}

onMounted(load)
</script>

<style scoped>
.dash {
  display: flex;
  flex-direction: column;
  gap: var(--sp-4);
}

.stats {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--sp-3);
}

@media (min-width: 900px) {
  .stats {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (min-width: 1400px) {
  .stats {
    grid-template-columns: repeat(6, minmax(0, 1fr));
  }
}

.stat-sk {
  display: flex;
  gap: var(--sp-3);
  padding: var(--sp-4);
  border-radius: var(--r-lg);
}

.stat-sk-body {
  flex: 1;
}

.cols {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--sp-4);
}

@media (min-width: 1024px) {
  .cols {
    grid-template-columns: minmax(0, 1.55fr) minmax(0, 1fr);
    align-items: start;
  }
}

.panel {
  padding: 0;
  overflow: hidden;
}

.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-3);
  padding: 14px 16px;
  border-bottom: 1px solid var(--line);
  background: var(--glass-bg-2);
}

.panel-titles h2 {
  font-size: var(--fs-13);
  font-weight: var(--fw-bold);
  letter-spacing: var(--ls-tight);
  color: var(--ink-1);
}

.panel-titles p {
  margin-top: 2px;
  font-size: var(--fs-11);
  color: var(--ink-3);
}

.jobs-list {
  display: flex;
  flex-direction: column;
  padding: 6px;
  gap: 1px;
}

.job {
  display: grid;
  grid-template-columns: 26px minmax(0, 1fr) auto auto auto;
  align-items: center;
  gap: var(--sp-2);
  padding: 9px 10px;
  border-radius: var(--r-sm);
  transition: background var(--t);
}

.job:hover {
  background: var(--glass-bg-2);
}

.job-ico {
  width: 26px;
  height: 26px;
  display: grid;
  place-items: center;
  border-radius: var(--r-xs);
  background: var(--glass-bg-2);
  border: 1px solid var(--line);
  color: var(--ink-3);
}

.job-id {
  font-size: var(--fs-12);
  font-weight: var(--fw-semibold);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--ink-1);
}

.job-next {
  font-size: var(--fs-11);
  color: var(--ink-2);
  white-space: nowrap;
}

.job-abs {
  font-size: var(--fs-11);
  white-space: nowrap;
}

.side {
  display: flex;
  flex-direction: column;
  gap: var(--sp-4);
}

.rate {
  display: flex;
  align-items: center;
  gap: var(--sp-4);
  padding: var(--sp-4);
}

.rate-num {
  display: flex;
  align-items: baseline;
  gap: 1px;
  font-family: var(--font-mono);
  font-size: var(--fs-18);
  font-weight: var(--fw-bold);
  letter-spacing: var(--ls-tight);
  color: var(--ink-1);
}

.pct {
  font-size: var(--fs-10);
  color: var(--ink-3);
}

.rate-txt h3 {
  font-size: var(--fs-13);
  font-weight: var(--fw-bold);
  color: var(--ink-1);
}

.rate-txt p {
  margin-top: 3px;
  font-size: var(--fs-11);
  color: var(--ink-3);
}

.rate-txt p .mono {
  color: var(--ink-1);
  font-weight: var(--fw-semibold);
}

.quick {
  padding: 0;
  overflow: hidden;
}

.quick-list {
  padding: 6px;
}

.quick-item {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  padding: 9px 10px;
  border-radius: var(--r-sm);
  transition: background var(--t);
}

.quick-item:hover {
  background: var(--glass-bg-2);
}

.quick-ico {
  width: 26px;
  height: 26px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: var(--r-xs);
  background: var(--acc-soft);
  color: var(--acc);
}

.quick-txt {
  display: flex;
  flex-direction: column;
  line-height: 1.4;
  min-width: 0;
  flex: 1;
}

.quick-txt strong {
  font-size: var(--fs-12);
  font-weight: var(--fw-semibold);
  color: var(--ink-1);
}

.quick-txt .faint {
  font-size: var(--fs-11);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.quick-go {
  color: var(--ink-3);
  transition:
    transform var(--t),
    color var(--t);
}

.quick-item:hover .quick-go {
  color: var(--acc);
  transform: translateX(2px);
}

.quick-foot {
  padding: 0 12px 12px;
}

@media (max-width: 640px) {
  .job {
    grid-template-columns: 26px minmax(0, 1fr) auto;
    row-gap: 6px;
  }

  .job-next {
    display: none;
  }

  .job-abs {
    grid-column: 2;
    grid-row: 2;
  }
}
</style>

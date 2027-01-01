<template>
  <div class="desk-dashboard">
    <HealthAlerts :stats="stats" />
    <section class="metrics" aria-labelledby="desk-metrics-title" :aria-busy="loading">
      <header class="section-head metrics-head">
        <div>
          <p class="eyebrow">OPERATIONS</p>
          <h2 id="desk-metrics-title" class="section-title">运营快照</h2>
        </div>
        <AppButton variant="outline" size="sm" :loading="loading" @click="load">
          <template #icon><Icon name="refresh" :size="15" /></template>
          刷新概览
        </AppButton>
      </header>
      <DeskState v-if="statsError" class="inline-state" kind="error" title="统计暂不可用" :hint="statsError" />
      <dl class="metrics-grid">
        <div v-for="m in metrics" :key="m.label" class="metric">
          <RouterLink :to="m.to" class="metric-link" :aria-label="`${m.label}，查看详情`">
            <dt>{{ m.label }} <Icon name="arrowRight" :size="13" class="metric-arrow" /></dt>
            <dd class="metric-value mono">
              {{ m.value === undefined ? '—' : formatInt(m.value) }}<span v-if="m.value !== undefined" class="metric-unit">{{ m.unit }}</span>
            </dd>
            <dd class="metric-note faint">{{ m.note }}</dd>
          </RouterLink>
        </div>
      </dl>
      <TrendChart :stats="stats" />
      <RatioBars :stats="stats" />
      <div class="ops-strip" aria-label="今日与账号状态">
        <div v-for="item in todayItems" :key="item.label" class="ops-cell">
          <span class="ops-label">{{ item.label }}</span>
          <strong class="mono">{{ item.value === undefined ? '—' : formatInt(item.value) }}</strong>
          <span class="faint ops-note">{{ item.note }}</span>
        </div>
      </div>
    </section>

    <div class="dashboard-ledgers">
      <section class="ledger" aria-labelledby="desk-queue-title" :aria-busy="loading">
        <header class="section-head">
          <div>
            <p class="eyebrow">TASK QUEUE</p>
            <h2 id="desk-queue-title" class="section-title">调度任务</h2>
            <p class="faint section-note">查看下次运行时间，也可手动触发任务。</p>
          </div>
          <AppButton variant="outline" size="sm" :loading="loading" @click="load">刷新状态</AppButton>
        </header>
        <DeskState v-if="jobsError" class="inline-state" kind="error" title="调度状态暂不可用" :hint="jobsError" />
        <DeskState v-else-if="loading && !jobs.length" kind="loading" icon="clock" title="正在读取调度任务…" />
        <DeskState v-else-if="!jobs.length" icon="server" title="没有已调度的任务" hint="后台未返回定时任务。若短信持续不更新，请检查调度器是否启用。" />
        <ul v-if="jobs.length" class="ledger-list" role="list">
          <li v-for="job in jobs" :key="job.id" class="job-row">
            <div>
              <strong>{{ jobLabels[job.id] ?? job.id }}</strong>
              <p v-if="jobLabels[job.id]" class="mono faint secondary">{{ job.id }}</p>
            </div>
            <div class="job-time">
              <span>{{ job.next_run ? relativeTime(job.next_run) : '未调度' }}</span>
              <time v-if="job.next_run" :datetime="job.next_run" class="mono faint secondary">{{ shortTime(job.next_run) }}</time>
            </div>
            <span v-if="['sms_poller', 'telegram_daily_report', 'renewal_reminder'].includes(job.id)" class="faint secondary">{{ job.id === 'sms_poller' ? '自动错峰' : job.id === 'renewal_reminder' ? '上海 09:10' : '上海 09:00' }}</span>
            <AppButton v-else
              variant="ghost"
              size="sm"
              :loading="running === job.id"
              :disabled="!!running"
              :aria-label="`立即运行：${jobLabels[job.id] ?? job.id}`"
              @click="runJob(job.id)"
            >立即运行</AppButton>
          </li>
        </ul>
      </section>

      <section class="ledger" aria-labelledby="desk-activity-title" :aria-busy="loading">
        <header class="section-head">
          <div>
            <p class="eyebrow">RECENT ACTIVITY</p>
            <h2 id="desk-activity-title" class="section-title">最近活动</h2>
            <p class="faint section-note">最近 5 条后台审计记录。</p>
          </div>
          <RouterLink to="/admin/logs" class="btn btn-ghost btn-sm">
            查看日志 <Icon name="arrowRight" :size="15" />
          </RouterLink>
        </header>
        <DeskState v-if="activityError" class="inline-state" kind="error" title="活动记录暂不可用" :hint="activityError" />
        <DeskState v-else-if="loading && !activity.length" kind="loading" icon="clock" title="正在读取最近活动…" />
        <DeskState v-else-if="!activity.length" icon="timeline" title="暂无审计记录" hint="完成后台操作后，相关活动会出现在这里。" />
        <ul v-if="activity.length" class="ledger-list" role="list">
          <li v-for="entry in activity" :key="entry.id" class="activity-row">
            <div>
              <strong>{{ auditActionLabel(entry.action) }}</strong>
              <p class="faint secondary">{{ entry.actor || '未知操作者' }}</p>
            </div>
            <time v-if="entry.created_at" :datetime="entry.created_at" class="mono faint" :title="fullTime(entry.created_at)">{{ shortTime(entry.created_at) }}</time>
            <span v-else class="faint">时间未知</span>
          </li>
        </ul>
      </section>
    </div>

    <nav class="shortcuts" aria-label="后台快捷操作">
      <RouterLink v-for="item in shortcuts" :key="item.to" :to="item.to" class="shortcut">
        <Icon :name="item.icon" :size="16" />
        <span>{{ item.label }}</span>
        <Icon name="arrowRight" :size="14" class="shortcut-arrow" />
      </RouterLink>
    </nav>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { useMessage } from '@/feedback'
import { useLatest } from '@/utils/useLatest'
import AppButton from '@/components/AppButton.vue'
import DeskState from '@/components/admin/DeskState.vue'
import HealthAlerts from '@/components/admin/dashboard/HealthAlerts.vue'
import RatioBars from '@/components/admin/dashboard/RatioBars.vue'
import TrendChart from '@/components/admin/dashboard/TrendChart.vue'
import Icon from '@/components/Icon.vue'
import type { IconName } from '@/components/icons'
import { auditActionLabel } from '@/components/admin/auditLabels'
import { apiGet, apiPost, ApiError } from '@/api/client'
import type { AuditLog, JobRow, Paged, Stats } from '@/api/types'
import { formatInt } from '@/utils/format'
import { fullTime, relativeTime, shortTime } from '@/utils/time'

const message = useMessage()
const stats = ref<Stats | null>(null)
const jobs = ref<JobRow[]>([])
const activity = ref<AuditLog[]>([])
const running = ref<string | null>(null)
const statsError = ref('')
const jobsError = ref('')
const activityError = ref('')
const { loading, run } = useLatest(true)

const metrics = computed(() => {
  const s = stats.value
  return [
    { label: '正常账号', value: s?.accounts_active, unit: '个', to: '/admin/accounts?status=active', note: s ? `共 ${formatInt(s.accounts)} 个账号` : '账号池' },
    { label: '生效号码', value: s?.numbers_active, unit: '个', to: '/admin/numbers?status=active', note: s ? `共 ${formatInt(s.numbers)} 个 · 已公开 ${formatInt(s.numbers_public)} 个` : '已购号码' },
    {
      label: '站点用户', value: s?.site_users_active, unit: '人', to: '/admin/site-users',
      note: s ? `共 ${formatInt(s.site_users)} 个 · ${formatInt(s.api_keys)} 个 API Key` : '已注册站点账号',
    },
    {
      label: '待真实续费', value: s?.renewals_needed, unit: '个', to: '/admin/numbers?renewal=1',
      note: '用户使用期已超过上游服务期，需要到上游续费',
    },
    {
      label: '公开号码查询', value: s?.public_polls, unit: '次', to: '/admin/numbers?public=1',
      note: '公开号码按需刷新累计次数，不占用后台轮询队列',
    },
    { label: '累计短信', value: s?.sms, unit: '条', to: '/admin/numbers', note: '本地已接收并保存' },
    {
      label: '已支付订单', value: s?.orders_paid, unit: '笔', to: '/admin/orders?status=paid',
      note: s?.orders ? `共 ${formatInt(s.orders)} 笔 · 支付成功率 ${Math.round(s.pay_success_rate * 100)}%` : s ? '尚无订单' : '全部订单',
    },
  ]
})

const todayItems = computed(() => {
  const s = stats.value
  return [
    { label: '今日短信', value: s?.sms_today, note: '今日入库' },
    { label: '今日查询', value: s?.polls_today, note: '今日有上游查询的号码' },
    { label: '今日新用户', value: s?.site_users_today, note: '站点注册' },
    { label: '今日兑换', value: s?.redemptions_today, note: '号码兑换次数' },
    { label: '待重登账号', value: s?.accounts_need_relogin, note: s ? `已封禁 ${s.accounts_banned ?? 0} · 已禁用 ${s.accounts_disabled ?? 0}` : '账号状态' },
    { label: '空账号', value: s?.accounts_empty, note: s ? `${formatInt(s.accounts_with_numbers ?? 0)} 个持有号码` : '可用于选号' },
    { label: '7 天内到期', value: s?.numbers_expiring_7d, note: '生效号码' },
    { label: 'Turnstile 人机验证', value: s?.turnstile_enabled ? 1 : 0, note: s?.turnstile_enabled ? '已启用' : '未启用' },
  ]
})

const jobLabels: Partial<Record<string, string>> = {
  sms_poller: '短信轮询',
  order_watcher: '订单轮询',
  keepalive_dispatch: '账号保活',
  expire_sweep: '到期检查',
  telegram_daily_report: 'Telegram 日报',
  renewal_reminder: '真实续费提醒',
}

const shortcuts: { to: string; label: string; icon: IconName }[] = [
  { to: '/admin/orders/new', label: '选号下单', icon: 'wallet' },
  { to: '/admin/accounts', label: '账号池', icon: 'users' },
  { to: '/admin/numbers', label: '我的号码', icon: 'phone' },
  { to: '/admin/orders', label: '订单', icon: 'receipt' },
  { to: '/admin/numbers?renewal=1', label: '待真实续费', icon: 'alert' },
]

function errorText(reason: unknown) {
  return reason instanceof ApiError ? reason.message : '请稍后刷新重试。'
}

async function load() {
  await run(async (signal) => {
    const [s, j, a] = await Promise.allSettled([
      apiGet<Stats>('/admin/stats', undefined, { signal }),
      apiGet<{ items: JobRow[] }>('/admin/jobs', undefined, { signal }),
      apiGet<Paged<AuditLog>>('/admin/audit-logs', { page: 1, size: 5 }, { signal }),
    ])
    if (signal.aborted) return
    if (s.status === 'fulfilled') stats.value = s.value
    if (j.status === 'fulfilled') jobs.value = j.value.items
    if (a.status === 'fulfilled') activity.value = a.value.items
    statsError.value = s.status === 'rejected' ? errorText(s.reason) : ''
    jobsError.value = j.status === 'rejected' ? errorText(j.reason) : ''
    activityError.value = a.status === 'rejected' ? errorText(a.reason) : ''
  })
}

async function runJob(id: string) {
  if (running.value) return
  running.value = id
  try {
    await apiPost(`/admin/jobs/${id}/run`)
    message.success(`已运行：${jobLabels[id] ?? id}`)
    await load()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '触发任务失败')
  } finally {
    running.value = null
  }
}

onMounted(load)
</script>

<style scoped>
.desk-dashboard {
  display: grid;
  gap: clamp(18px, 3vw, 32px);
  min-width: 0;
  container-type: inline-size;
}

.metrics,
.ledger {
  border: 1px solid var(--line);
  border-radius: var(--r-lg, 12px);
  background: var(--surface);
  min-width: 0;
}

.section-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 16px;
  padding: clamp(11px, 1.8vw, 18px);
  border-bottom: 1px solid var(--line);
}

.section-head :is(h2, .section-note) { margin-top: 3px; }
.section-note, .secondary { font-size: var(--fs-12, 12px); }
.inline-state { border-bottom: 1px solid var(--line); }

.metrics-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  margin: 0;
}

.metric {
  min-width: 0;
  overflow-wrap: anywhere;
}
.metric-link { padding: clamp(11px, 2vw, 18px); }

.metric + .metric { border-left: 1px solid var(--line); }
.metric:nth-child(3n + 1) { border-left: 0; }
.metric:nth-child(n + 4) { border-top: 1px solid var(--line); }
.metric-link { display: block; min-height: 44px; color: inherit; }
.metric-link:hover dt { text-decoration: underline; text-underline-offset: 3px; }
.metric-arrow { vertical-align: -2px; color: var(--ink-3); }
.metric dt { display: flex; align-items: center; gap: 4px; color: var(--ink-2); font-weight: 600; }
.metric dd { margin: 0; }
.metric .metric-value {
  margin: 3px 0 4px;
  color: var(--ink-1);
  font-size: clamp(22px, 3vw, 34px);
  font-weight: 700;
  line-height: 1.05;
  letter-spacing: -.045em;
}

.metric-unit {
  margin-left: 5px;
  color: var(--ink-2);
  font: 500 var(--fs-12, 12px) var(--font-sans, sans-serif);
  letter-spacing: normal;
}

.metric-note { font-size: var(--fs-12, 12px); }

.dashboard-ledgers {
  display: grid;
  grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr);
  align-items: start;
  gap: 16px;
}

.job-row,
.activity-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  gap: 5px 12px;
  padding: 10px clamp(12px, 1.8vw, 18px);
  overflow-wrap: anywhere;
}

.job-row { grid-template-columns: minmax(0, 1fr) auto auto; }
.job-time { line-height: 1.45; }
.job-time time { display: block; }
.job-row + .job-row, .activity-row + .activity-row { border-top: 1px solid var(--line); }
.activity-row time { font-size: var(--fs-12, 12px); }

.shortcuts {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px 20px;
  border-top: 1px solid var(--line);
}

.shortcut {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 44px;
  color: var(--acc);
  font-weight: 600;
}

.shortcut-arrow { margin-left: auto; flex: none; }
.shortcut:hover span { text-decoration: underline; text-underline-offset: 3px; }

@container (max-width: 730px) {
  .dashboard-ledgers { grid-template-columns: minmax(0, 1fr); }
}

@container (max-width: 535px) {
  .metrics-grid, .shortcuts { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .metric:nth-child(odd) { border-left: 0; }
  .metric:nth-child(n + 3) { border-top: 1px solid var(--line); }
  .job-row { grid-template-columns: minmax(0, 1fr) auto; }
  .job-row > .btn { grid-column: 2; grid-row: 1 / span 2; }
  .job-time { grid-column: 1; display: flex; flex-wrap: wrap; align-items: baseline; gap: 0 8px; }
  .job-time > span { font-size: var(--fs-12, 12px); }
}
.ops-strip { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); border-top: 1px solid var(--line); }
.ops-cell { display: grid; gap: 2px; padding: 10px 14px; border-inline-end: 1px solid var(--line); border-bottom: 1px solid var(--line); min-width: 0; }
.ops-cell:nth-child(4n) { border-inline-end: 0; }
.ops-cell strong { font-size: var(--fs-20, 20px); line-height: 1.15; }
.ops-label { font-size: var(--fs-12, 12px); color: var(--ink-3); }
.ops-note { font-size: var(--fs-11, 11px); overflow-wrap: anywhere; }
@media (max-width: 760px) { .ops-strip { grid-template-columns: repeat(2, minmax(0, 1fr)); } .ops-cell:nth-child(4n) { border-inline-end: 1px solid var(--line); } .ops-cell:nth-child(2n) { border-inline-end: 0; } }
</style>

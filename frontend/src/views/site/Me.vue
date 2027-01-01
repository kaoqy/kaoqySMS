<template>
  <div class="sd-page">
    <header class="sd-header">
      <div>
        <p class="eyebrow accent">SIGNAL DESK / PRIVATE</p>
        <h1 class="display-type">我的工作台</h1>
        <p class="faint">管理已兑换的号码、私有短信、Agent 接入与站点账号设置。</p>
        <p v-if="auth.email || auth.oauth" class="account-origin">
          <span v-if="auth.oauth" class="origin-chip"><Icon name="globe" :size="13" />NodeLoc</span>
          <span v-if="auth.email" class="mono">{{ auth.email }}</span>
        </p>
      </div>
      <div class="sd-actions">
        <span v-if="auth.username && !sessionInvalid" class="sd-flag"><Icon name="lock" :size="14" />{{ auth.username }}</span>
        <RouterLink to="/" class="btn btn-ghost"><Icon name="signal" :size="16" />公开目录</RouterLink>
        <RouterLink :to="{ name: 'siteShop' }" class="btn btn-primary"><Icon name="ticket" :size="16" />兑换号码</RouterLink>
      </div>
    </header>
    <SiteSessionNotice v-if="sessionInvalid" next="/me" @recovered="sessionInvalid = false" />
    <template v-else>
      <section class="me-overview" aria-label="我的号码概览">
        <div class="me-stat accent">
          <span class="stat-icon"><Icon name="phone" :size="17" /></span><span class="eyebrow">PRIVATE LINES</span>
          <strong class="mono">{{ summary ? summary.numbers : '—' }}</strong>
          <span class="faint">持有号码</span>
        </div>
        <div class="me-stat">
          <span class="stat-icon"><Icon name="inbox" :size="17" /></span><span class="eyebrow">MESSAGES</span>
          <strong class="mono">{{ summary ? formatInt(summary.sms) : '—' }}</strong>
          <span class="faint">累计短信</span>
        </div>
        <div class="me-stat" :class="{ warn: summary && summary.expiring > 0 }">
          <span class="stat-icon"><Icon name="clock" :size="17" /></span><span class="eyebrow">EXPIRING</span>
          <strong class="mono">{{ summary ? summary.expiring : '—' }}</strong>
          <span class="faint">7 天内到期</span>
        </div>
        <div class="me-stat">
          <span class="stat-icon"><Icon name="calendar" :size="17" /></span><span class="eyebrow">LATEST</span>
          <strong class="mono me-stat-time">{{ summary?.latest ? relativeTime(summary.latest) : '暂无' }}</strong>
          <span class="faint">最晚到期</span>
        </div>
        <div v-if="summaryLoading" class="me-overview-loading" aria-hidden="true">
          <span class="skeleton skeleton-line mid" /><span class="skeleton skeleton-line short" /><span class="skeleton skeleton-line mid" /><span class="skeleton skeleton-line short" />
        </div>
      </section>
      <section class="quick-grid" aria-label="快捷入口">
        <button type="button" class="quick-card" @click="goTab('inbox')">
          <span class="quick-icon"><Icon name="inbox" :size="19" /></span>
          <span><strong>查看短信</strong><small>打开私有号码收件箱</small></span><Icon name="arrowRight" :size="16" />
        </button>
        <RouterLink :to="{ name: 'siteShop' }" class="quick-card">
          <span class="quick-icon"><Icon name="ticket" :size="19" /></span>
          <span><strong>兑换新号码</strong><small>使用兑换码添加号码</small></span><Icon name="arrowRight" :size="16" />
        </RouterLink>
        <button type="button" class="quick-card" @click="goTab('api')">
          <span class="quick-icon"><Icon name="key" :size="19" /></span>
          <span><strong>API / MCP</strong><small>管理 Agent 接入密钥</small></span><Icon name="arrowRight" :size="16" />
        </button>
        <button type="button" class="quick-card" @click="goTab('telegram')">
          <span class="quick-icon"><Icon name="send" :size="19" /></span>
          <span><strong>Telegram 通知</strong><small>新短信实时推送</small></span><Icon name="arrowRight" :size="16" />
        </button>
      </section>
      <section v-if="recentNumbers.length" class="recent-panel" aria-labelledby="recent-title">
        <header><div><p class="eyebrow accent">RECENT LINES</p><h2 id="recent-title" class="section-title">号码状态一览</h2></div>
          <button type="button" class="btn btn-ghost btn-sm" @click="goTab('numbers')">全部号码 <Icon name="arrowRight" :size="14" /></button></header>
        <ul class="recent-list" role="list">
          <li v-for="line in recentNumbers" :key="line.id">
            <span class="recent-country mono">{{ line.country_code || '—' }}</span>
            <span class="recent-main"><strong class="mono">{{ formatPhone(line.phone_number, line.phone_display) }}</strong>
              <small>{{ line.label || (line.entitlement_active ? '使用中' : '使用期已结束') }} · {{ line.sms_count }} 条短信</small></span>
            <span class="recent-state" :class="{ warn: line.expiring_soon || !line.entitlement_active }">
              {{ !line.entitlement_active ? '已结束' : line.expiring_soon ? '即将到期' : '正常' }}
            </span>
            <button type="button" class="btn btn-outline btn-sm" @click="inboxNumber = line">收件箱</button>
          </li>
        </ul>
      </section>
      <div ref="tablist" class="private-tabs" role="tablist" aria-label="我的工作台分区" @focusout="leaveTabs">
        <button v-for="item in tabs" :id="`me-tab-${item.value}`" :key="item.value" type="button" role="tab"
          :aria-selected="tab === item.value" :aria-controls="`me-panel-${item.value}`" :tabindex="focusedTab === item.value ? 0 : -1"
          @click="tab = focusedTab = item.value" @keydown="onTabKey($event, item.value)">
          <Icon :name="item.icon" :size="15" />{{ item.label }}
        </button>
      </div>
      <section v-for="item in tabs" :id="`me-panel-${item.value}`" :key="item.value" :hidden="tab !== item.value"
        role="tabpanel" :aria-labelledby="`me-tab-${item.value}`" tabindex="0" class="desk-tabpanel">
        <template v-if="tab === item.value">
          <SiteNumbersLedger v-if="tab === 'numbers' || tab === 'inbox'" :inbox="tab === 'inbox'"
            @open="inboxNumber = $event" @fail="handleFailure" />
          <!-- @vue-generic {import('@/api/siteTypes').SiteRedemption} -->
          <DeskList v-else-if="tab === 'records'" label="兑换记录" path="/site/my/redemptions" @fail="handleFailure">
            <template #toolbar="{ busy, reload }">
              <div class="sd-toolbar">
                <div><p class="eyebrow accent">REDEMPTIONS</p><h2 class="section-title">兑换记录</h2><p class="sd-note">记录中的号码与兑换码始终脱敏。</p></div>
                <AppButton size="sm" variant="outline" :loading="busy" @click="reload">
                  <template #icon><Icon name="refresh" :size="15" /></template>刷新记录
                </AppButton>
              </div>
            </template>
            <template #default="{ items }"><RedemptionLedger :items="items" /></template>
            <template #empty><EmptyState title="还没有兑换记录" icon="receipt" hint="兑换成功后，记录会出现在这里。" /></template>
          </DeskList>
          <SiteApiKeys v-else-if="tab === 'api'" />
          <SiteTelegramForm v-else-if="tab === 'telegram'" @fail="handleFailure" />
          <SitePasswordForm v-else @fail="handleFailure" />
        </template>
      </section>
      <SiteInbox :number="inboxNumber" @close="inboxNumber = null" @fail="handleFailure" />
    </template>
  </div>
</template>

<script setup lang="ts">
import { defineAsyncComponent, nextTick, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import AppButton from '@/components/AppButton.vue'
import EmptyState from '@/components/EmptyState.vue'
import Icon from '@/components/Icon.vue'
import DeskList from '@/components/siteDesk/DeskList.vue'
import SiteInbox from '@/components/siteDesk/SiteInbox.vue'
import SiteNumbersLedger from '@/components/siteDesk/SiteNumbersLedger.vue'
import SiteSessionNotice from '@/components/siteDesk/SiteSessionNotice.vue'
import SkeletonRows from '@/components/SkeletonRows.vue'

// 非默认标签页懒加载：首屏只下号码清单，API/Telegram/密码/记录点开才取 chunk。
const asyncTab = (loader: () => Promise<unknown>) => defineAsyncComponent({
  loader: loader as () => Promise<never>,
  loadingComponent: SkeletonRows,
  delay: 120,
})
const RedemptionLedger = asyncTab(() => import('@/components/siteDesk/RedemptionLedger.vue'))
const SiteApiKeys = asyncTab(() => import('@/components/siteDesk/SiteApiKeys.vue'))
const SiteTelegramForm = asyncTab(() => import('@/components/siteDesk/SiteTelegramForm.vue'))
const SitePasswordForm = asyncTab(() => import('@/components/siteDesk/SitePasswordForm.vue'))
import { apiGet, ApiError } from '@/api/client'
import type { SiteNumber } from '@/api/siteTypes'
import type { Paged } from '@/api/types'
import { formatInt, formatPhone } from '@/utils/format'
import { relativeTime } from '@/utils/time'
import { useSiteAuthStore } from '@/stores/siteAuth'

const tabs = [
  { value: 'numbers', label: '我的号码', icon: 'phone' },
  { value: 'inbox', label: '收到的短信', icon: 'inbox' },
  { value: 'records', label: '兑换记录', icon: 'receipt' },
  { value: 'api', label: 'API / MCP', icon: 'key' },
  { value: 'telegram', label: 'Telegram 设置', icon: 'send' },
  { value: 'password', label: '修改密码', icon: 'shield' },
] as const
type Tab = typeof tabs[number]['value']
const auth = useSiteAuthStore()
const route = useRoute()
const initialTab = tabs.some(item => item.value === route.query.tab) ? route.query.tab as Tab : 'numbers'
const tab = ref<Tab>(initialTab)
const focusedTab = ref<Tab>(initialTab)
const tablist = ref<HTMLElement | null>(null)
const inboxNumber = ref<SiteNumber | null>(null)
const sessionInvalid = ref(false)
const summary = ref<{ numbers: number; sms: number; expiring: number; latest: string | null } | null>(null)
const summaryLoading = ref(true)
const recentNumbers = ref<SiteNumber[]>([])

async function loadSummary() {
  summaryLoading.value = true
  try {
    const data = await apiGet<Paged<SiteNumber>>('/site/my/numbers', { page: 1, size: 100 })
    const items = data.items
    recentNumbers.value = items.slice(0, 3)
    summary.value = {
      numbers: data.total ?? items.length,
      sms: items.reduce((sum, n) => sum + (n.sms_count || 0), 0),
      expiring: items.filter((n) => !n.expired && n.days_left != null && n.days_left <= 7).length,
      latest: items.map((n) => n.expire_at).filter(Boolean).sort().at(-1) ?? null,
    }
  } catch {
    summary.value = null
    recentNumbers.value = []
  } finally {
    summaryLoading.value = false
  }
}
onMounted(() => { void loadSummary() })

function goTab(value: Tab) { tab.value = focusedTab.value = value }
async function onTabKey(event: KeyboardEvent, from: Tab) {
  const index = tabs.findIndex(item => item.value === from)
  let target: number
  if (event.key === 'ArrowRight') target = (index + 1) % tabs.length
  else if (event.key === 'ArrowLeft') target = (index + tabs.length - 1) % tabs.length
  else if (event.key === 'Home') target = 0
  else if (event.key === 'End') target = tabs.length - 1
  else return
  event.preventDefault()
  focusedTab.value = tabs[target].value
  await nextTick()
  tablist.value?.querySelector<HTMLElement>(`#me-tab-${focusedTab.value}`)?.focus()
}
function leaveTabs(event: FocusEvent) {
  if (!(event.relatedTarget instanceof Node) || !tablist.value?.contains(event.relatedTarget)) focusedTab.value = tab.value
}
function handleFailure(error: unknown) {
  if (error instanceof ApiError && error.status === 401) {
    inboxNumber.value = null
    sessionInvalid.value = true
  }
}
watch(() => auth.username, (username, previous) => {
  if (previous && username !== previous) {
    inboxNumber.value = null
    sessionInvalid.value = true
  }
})
</script>

<style scoped>
.private-tabs {
  display: flex; gap: 4px; padding: 5px; overflow-x: auto; scrollbar-width: none;
  border: 1px solid var(--line); border-radius: var(--r-full); background: var(--muted-surface);
}
.private-tabs::-webkit-scrollbar { display: none; }
.private-tabs button {
  display: inline-flex; flex: 1 0 auto; align-items: center; justify-content: center; gap: 6px;
  min-height: 42px; padding: 6px 14px; border: 0; border-radius: var(--r-full); background: transparent;
  color: var(--ink-2); font-weight: var(--fw-semibold); font-size: var(--fs-13); cursor: pointer; white-space: nowrap;
}
.private-tabs button:hover { color: var(--ink-1); background: color-mix(in srgb, var(--surface) 70%, transparent); }
.private-tabs button[aria-selected='true'] { color: var(--on-acc); background: var(--acc); box-shadow: var(--sh-1); font-weight: var(--fw-bold); }
.desk-tabpanel { min-width: 0; }
.account-origin { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px; margin-top: 8px; color: var(--ink-3); font-size: var(--fs-12); overflow-wrap: anywhere; }
.me-overview { position: relative; display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
.me-stat {
  position: relative; display: grid; gap: 3px; min-width: 0; padding: 16px; overflow: hidden;
  border: 1px solid var(--line); border-radius: 18px; background: var(--surface); box-shadow: var(--sh-1);
}
.me-stat.accent { color: var(--desk-ink); border-color: var(--desk); background: radial-gradient(300px 150px at 100% -30%, var(--desk-soft), transparent 65%), var(--desk); }
.me-stat.accent .eyebrow, .me-stat.accent .faint { color: var(--desk-dim); }
.me-stat.warn { border-color: color-mix(in srgb, var(--warn) 45%, var(--line)); background: var(--warn-soft); }
.stat-icon {
  display: grid; place-items: center; width: 36px; height: 36px; margin-bottom: 7px;
  border-radius: 11px; color: var(--acc); background: var(--acc-soft);
}
.me-stat.accent .stat-icon { color: var(--desk-signal); background: var(--desk-soft); }
.me-stat.warn .stat-icon { color: var(--warn); background: color-mix(in srgb, var(--warn) 14%, var(--surface)); }
.me-stat .eyebrow { font-size: var(--fs-10); letter-spacing: .11em; color: var(--ink-3); }
.me-stat strong { font-size: clamp(1.55rem, 3vw, 2.15rem); line-height: 1.12; overflow-wrap: anywhere; }
.me-stat .me-stat-time { font-size: var(--fs-18); padding-block: 6px; }
.me-overview-loading { position: absolute; inset: 0; display: grid; gap: 5px; align-content: center; padding: 10px 14px; border-radius: 18px; background: var(--surface); }
.quick-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }
.quick-card {
  display: flex; align-items: center; gap: 11px; min-width: 0; min-height: 76px; padding: 14px;
  border: 1px solid var(--line); border-radius: 16px; background: var(--surface); color: var(--ink-1);
  text-align: left; cursor: pointer; box-shadow: var(--sh-1); transition: transform var(--t), border-color var(--t);
}
.quick-card:hover { transform: translateY(-2px); border-color: var(--acc-line); }
.quick-card > span:nth-child(2) { display: grid; gap: 2px; min-width: 0; margin-right: auto; }
.quick-card strong { font-size: var(--fs-14); }
.quick-card small { color: var(--ink-3); font-size: var(--fs-11); line-height: 1.35; overflow-wrap: anywhere; }
.quick-card > svg { color: var(--ink-3); flex: none; }
.quick-icon { display: grid; place-items: center; width: 42px; height: 42px; flex: none; border-radius: 13px; color: var(--acc); background: var(--acc-soft); }
.recent-panel { padding: clamp(15px, 2.4vw, 22px); border: 1px solid var(--line); border-radius: 18px; background: var(--surface); box-shadow: var(--sh-1); }
.recent-panel header { display: flex; align-items: end; justify-content: space-between; gap: 12px; margin-bottom: 10px; }
.recent-list { display: grid; }
.recent-list li { display: flex; align-items: center; gap: 12px; min-width: 0; padding-block: 11px; border-top: 1px solid var(--line); }
.recent-country { display: grid; place-items: center; width: 44px; min-height: 40px; flex: none; border-radius: var(--r-sm); color: var(--acc); background: var(--acc-soft); font-size: var(--fs-11); font-weight: 720; }
.recent-main { display: grid; gap: 2px; min-width: 0; margin-right: auto; }
.recent-main strong { font-size: var(--fs-16); overflow-wrap: anywhere; }
.recent-main small { color: var(--ink-3); font-size: var(--fs-12); overflow-wrap: anywhere; }
.recent-state { flex: none; padding: 3px 9px; border-radius: var(--r-full); color: var(--ok); background: var(--ok-soft); font-size: var(--fs-11); font-weight: 700; }
.recent-state.warn { color: var(--warn); background: var(--warn-soft); }
.origin-chip { display: inline-flex; align-items: center; gap: 4px; padding: 2px 7px; border-radius: var(--r-xs); color: var(--acc); background: var(--acc-soft); font-weight: 600; }
@media (max-width: 900px) { .quick-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 620px) {
  .me-overview { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 9px; }
  .me-stat { padding: 13px; border-radius: 15px; }
  .quick-grid { gap: 9px; }
  .quick-card { min-height: 68px; padding: 11px; gap: 9px; }
  .quick-icon { width: 38px; height: 38px; }
  .recent-list li { flex-wrap: wrap; }
  .recent-main { flex: 1 1 calc(100% - 60px); }
  .recent-state { margin-left: 56px; }
  .recent-list .btn { margin-left: auto; }
}
@media (max-width: 430px) { .quick-grid { grid-template-columns: minmax(0, 1fr); } }
</style>

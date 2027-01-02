<template>
  <div class="sd-page">
    <header class="sd-header">
      <div>
        <h1>我的工作台</h1>
        <p v-if="auth.email || auth.oauth" class="account-origin">
          <span v-if="auth.oauth" class="origin-chip"><Icon name="globe" :size="13" />NodeLoc</span>
          <span v-if="auth.email" class="mono">{{ auth.email }}</span>
        </p>
      </div>
      <div class="sd-actions">
        <RouterLink :to="{ name: 'siteShop' }" class="btn btn-primary"><Icon name="ticket" :size="16" />兑换号码</RouterLink>
      </div>
    </header>
    <SiteSessionNotice v-if="sessionInvalid" next="/me" @recovered="sessionInvalid = false" />
    <template v-else>
      <p v-if="summary" class="me-strip" aria-label="我的号码概览">
        <span><strong class="mono">{{ summary.numbers }}</strong> 个号码</span>
        <span><strong class="mono">{{ formatInt(summary.sms) }}</strong> 条短信</span>
        <span v-if="summary.expiring" class="warn-text"><strong class="mono">{{ summary.expiring }}</strong> 个 7 天内到期</span>
        <span v-if="summary.latest">最晚到期 {{ relativeTime(summary.latest) }}</span>
      </p>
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
                <h2 class="section-title">兑换记录</h2>
                <AppButton size="sm" variant="outline" :loading="busy" @click="reload">
                  <template #icon><Icon name="refresh" :size="15" /></template>刷新记录
                </AppButton>
              </div>
            </template>
            <template #default="{ items }"><RedemptionLedger :items="items" /></template>
            <template #empty><EmptyState title="还没有兑换记录" icon="receipt" hint="兑换成功后，记录会出现在这里。" /></template>
          </DeskList>
          <div v-else-if="tab === 'outbox'" class="sd-stack">
            <div class="sd-toolbar">
              <div><h2 class="section-title">发信箱</h2>
              <p class="sd-note">只显示你发出的短信，每账号配额 50 条。</p></div>
            </div>
            <OutboxList endpoint="/site/my/outbox" @fail="handleFailure" />
          </div>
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
import { computed, defineAsyncComponent, nextTick, onMounted, ref, watch } from 'vue'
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
const OutboxList = asyncTab(() => import('@/components/OutboxList.vue'))
import { apiGet, ApiError } from '@/api/client'
import type { SiteNumber } from '@/api/siteTypes'
import type { Paged } from '@/api/types'
import { formatInt, formatPhone } from '@/utils/format'
import { relativeTime } from '@/utils/time'
import { useSiteAuthStore } from '@/stores/siteAuth'

const allTabs = [
  { value: 'numbers', label: '我的号码', icon: 'phone' },
  { value: 'inbox', label: '收到的短信', icon: 'inbox' },
  { value: 'outbox', label: '发信箱', icon: 'send' },
  { value: 'records', label: '兑换记录', icon: 'receipt' },
  { value: 'api', label: 'API / MCP', icon: 'key' },
  { value: 'telegram', label: 'Telegram 设置', icon: 'send' },
  { value: 'password', label: '修改密码', icon: 'shield' },
] as const
type Tab = typeof allTabs[number]['value']
const auth = useSiteAuthStore()
// 发信箱入口仅在支持发信的 provider 号码/已有发信记录时出现，kitesim 不显示。
const tabs = computed(() => allTabs.filter(
  (item) => item.value !== 'outbox' || auth.hasOutbox))
const route = useRoute()
const initialTab = allTabs.some(item => item.value === route.query.tab) ? route.query.tab as Tab : 'numbers'
const tab = ref<Tab>(initialTab)
const focusedTab = ref<Tab>(initialTab)
const tablist = ref<HTMLElement | null>(null)
const inboxNumber = ref<SiteNumber | null>(null)
const sessionInvalid = ref(false)
const summary = ref<{ numbers: number; sms: number; expiring: number; latest: string | null } | null>(null)
const summaryLoading = ref(true)

async function loadSummary() {
  summaryLoading.value = true
  try {
    const data = await apiGet<Paged<SiteNumber>>('/site/my/numbers', { page: 1, size: 100 })
    const items = data.items
    summary.value = {
      numbers: data.total ?? items.length,
      sms: items.reduce((sum, n) => sum + (n.sms_count || 0), 0),
      expiring: items.filter((n) => !n.expired && n.days_left != null && n.days_left <= 7).length,
      latest: items.map((n) => n.expire_at).filter(Boolean).sort().at(-1) ?? null,
    }
  } catch {
    summary.value = null
  } finally {
    summaryLoading.value = false
  }
}
onMounted(() => { void loadSummary() })

async function onTabKey(event: KeyboardEvent, from: Tab) {
  const index = tabs.value.findIndex(item => item.value === from)
  let target: number
  if (event.key === 'ArrowRight') target = (index + 1) % tabs.value.length
  else if (event.key === 'ArrowLeft') target = (index + tabs.value.length - 1) % tabs.value.length
  else if (event.key === 'Home') target = 0
  else if (event.key === 'End') target = tabs.value.length - 1
  else return
  event.preventDefault()
  focusedTab.value = tabs.value[target].value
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
  display: flex; gap: 3px; padding: 4px; overflow-x: auto; scrollbar-width: none;
  border: 1px solid var(--line); border-radius: var(--r-full); background: var(--muted-surface);
}
.private-tabs::-webkit-scrollbar { display: none; }
.private-tabs button {
  display: inline-flex; flex: 1 0 auto; align-items: center; justify-content: center; gap: 6px;
  min-height: 40px; padding: 5px 12px; border: 0; border-radius: var(--r-full); background: transparent;
  color: var(--ink-2); font-weight: var(--fw-semibold); font-size: var(--fs-13); cursor: pointer; white-space: nowrap;
}
.private-tabs button:hover { color: var(--ink-1); background: color-mix(in srgb, var(--surface) 70%, transparent); }
.private-tabs button[aria-selected='true'] { color: var(--on-acc); background: var(--acc); box-shadow: var(--sh-1); font-weight: var(--fw-bold); }
.desk-tabpanel { min-width: 0; }
.account-origin { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px; margin-top: 6px; color: var(--ink-3); font-size: var(--fs-12); overflow-wrap: anywhere; }
.me-strip { display: flex; flex-wrap: wrap; gap: 4px 18px; color: var(--ink-3); font-size: var(--fs-12); }
.me-strip strong { color: var(--ink-1); font-size: var(--fs-14); }
.me-strip .warn-text { color: var(--warn); }
.origin-chip { display: inline-flex; align-items: center; gap: 4px; padding: 2px 7px; border-radius: var(--r-xs); color: var(--acc); background: var(--acc-soft); font-weight: 600; }
@media (max-width: 620px) {
  .sd-header { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: start; gap: 4px 12px; }
  .sd-header > div:first-child { display: contents; }
  .sd-header h1 { grid-column: 1; margin-block: 0; }
  .sd-header .sd-actions { grid-column: 2; grid-row: 1; align-self: center; }
  .sd-header > div:first-child > p:not(.eyebrow) { grid-column: 1 / -1; }
  .private-tabs button { min-height: 37px; padding: 4px 10px; }
}
</style>

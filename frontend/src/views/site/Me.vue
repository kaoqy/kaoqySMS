<template>
  <div class="sd-page">
    <header class="sd-header">
      <div>
        <p class="eyebrow accent">SIGNAL DESK / PRIVATE</p>
        <h1 class="display-type">我的工作台</h1>
        <p class="faint">管理已兑换的号码、私人短信、Agent 接入与站点账号设置。</p>
        <p v-if="auth.email || auth.oauth" class="account-origin">
          <span v-if="auth.oauth" class="origin-chip"><Icon name="globe" :size="13" />NodeLoc</span>
          <span v-if="auth.email" class="mono">{{ auth.email }}</span>
        </p>
      </div>
      <div class="sd-actions">
        <span v-if="auth.username && !sessionInvalid" class="sd-flag"><Icon name="lock" :size="14" />{{ auth.username }}</span>
        <RouterLink :to="{ name: 'siteShop' }" class="btn btn-outline"><Icon name="ticket" :size="16" />兑换号码</RouterLink>
      </div>
    </header>
    <SiteSessionNotice v-if="sessionInvalid" next="/me" @recovered="sessionInvalid = false" />
    <template v-else>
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
import { nextTick, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import AppButton from '@/components/AppButton.vue'
import EmptyState from '@/components/EmptyState.vue'
import Icon from '@/components/Icon.vue'
import DeskList from '@/components/siteDesk/DeskList.vue'
import RedemptionLedger from '@/components/siteDesk/RedemptionLedger.vue'
import SiteApiKeys from '@/components/siteDesk/SiteApiKeys.vue'
import SiteInbox from '@/components/siteDesk/SiteInbox.vue'
import SiteNumbersLedger from '@/components/siteDesk/SiteNumbersLedger.vue'
import SitePasswordForm from '@/components/siteDesk/SitePasswordForm.vue'
import SiteSessionNotice from '@/components/siteDesk/SiteSessionNotice.vue'
import SiteTelegramForm from '@/components/siteDesk/SiteTelegramForm.vue'
import { ApiError } from '@/api/client'
import type { SiteNumber } from '@/api/siteTypes'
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
.private-tabs { display: flex; flex-wrap: wrap; gap: 0 clamp(6px, 1.8vw, 17px); border-bottom: 1px solid var(--line-strong); }
.private-tabs button {
  display: inline-flex; align-items: center; justify-content: center; gap: 6px;
  min-width: 0; min-height: 44px; padding: 6px 9px;
  border: 0; border-bottom: 2px solid transparent; background: none;
  color: var(--ink-2); font-weight: var(--fw-semibold); font-size: var(--fs-13); cursor: pointer;
}
.private-tabs button:hover, .private-tabs button[aria-selected='true'] { color: var(--acc); background: var(--acc-soft-2); }
.private-tabs button[aria-selected='true'] { border-bottom-color: currentColor; font-weight: var(--fw-bold); }
.desk-tabpanel { min-width: 0; }
.account-origin { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px; margin-top: 8px; color: var(--ink-3); font-size: var(--fs-12); overflow-wrap: anywhere; }
.origin-chip { display: inline-flex; align-items: center; gap: 4px; padding: 2px 7px; border-radius: var(--r-xs); color: var(--acc); background: var(--acc-soft); font-weight: 600; }
</style>

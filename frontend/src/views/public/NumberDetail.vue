<template>
  <div class="inbox-page">
    <RouterLink to="/" class="back btn btn-ghost btn-sm"><Icon name="arrowLeft" :size="16" />号码目录</RouterLink>

    <EmptyState v-if="notFound" title="号码已不可见" icon="lock"
      hint="它可能已到期、已取消公开，或链接已失效。">
      <template #action><RouterLink class="btn btn-primary" to="/">返回号码目录</RouterLink></template>
    </EmptyState>
    <template v-else>
      <header class="inbox-header">
        <div class="inbox-identity">
          <h1 :class="detail ? 'mono' : ''">{{ detail ? formatPhone(detail.phone_number, detail.phone_display) : '号码收件箱' }}</h1>
          <div v-if="detail" class="inbox-label">
            <p v-if="detail.label">{{ detail.label }}</p>
            <span v-if="detail.country_code">{{ countryLabel(detail.country_code) }}</span>
            <DaysLeft :days-left="detail.days_left" :expire-at="detail.expire_at" :remaining-seconds="detail.remaining_seconds"
              :expired="detail.expired" :expiring-soon="detail.expiring_soon" />
            <span v-if="detail.expire_at"><time class="mono" :datetime="detail.expire_at" :title="fullTime(detail.expire_at, 'upstream')">{{ dateTime(detail.expire_at, 'upstream') }}</time> 到期</span>
          </div>
        </div>
        <div v-if="detail" class="header-actions">
          <CopyButton :text="detail.phone_number" label="复制号码" variant="outline" />
          <template v-if="canSend">
            <button type="button" class="btn btn-outline btn-sm" @click="openSend">
              <Icon name="send" :size="15" />发短信
            </button>
            <button type="button" class="btn btn-outline btn-sm" @click="openOutbox">
              <Icon name="inbox" :size="15" />发信箱
            </button>
          </template>
        </div>
      </header>

      <p v-if="detailError" class="notice bad" role="alert"><Icon name="alert" :size="16" /><span>{{ detailError }}</span><button class="btn btn-outline btn-sm retry" type="button" @click="retryDetail">重试</button></p>
      <p v-else-if="!detail" class="waiting" role="status"><span class="spin" aria-hidden="true" />正在读取号码…</p>

      <div v-if="detail" class="inbox-grid">
        <section class="message-ledger" aria-labelledby="inbox-title">
          <header class="toolbar">
            <h2 id="inbox-title" class="section-title">短信 <span v-if="fetchTime" class="item-count mono">{{ total }}</span></h2>
            <p class="auto-note"><span v-if="items.length < total">最近 {{ items.length }} 条 · </span>自动检查新短信<span v-if="fetchTime"> · <time class="mono" :datetime="fetchTime">{{ dateTime(fetchTime) }}</time> 读取</span></p>

          </header>
          <p v-if="smsError" role="alert" class="notice bad"><Icon name="alert" :size="16" /><span>{{ smsError }}</span><button class="btn btn-outline btn-sm retry" type="button" @click="retrySms">重试</button></p>
          <SmsList v-if="fetchTime || !smsError" :items="items" :loading="!fetchTime && !smsError"
            empty-title="还没有短信" empty-hint="该号码暂未收到短信。" />
        </section>

      </div>
    </template>
    <SendSmsDialog v-model="showSend" :endpoint="`/site/public-numbers/${slug}/sms/send`"
      :phone-display="detail ? formatPhone(detail.phone_number, detail.phone_display) : ''"
      :quota="sendQuota" @sent="onSent" />
  </div>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import CopyButton from '@/components/CopyButton.vue'
import DaysLeft from '@/components/DaysLeft.vue'
import EmptyState from '@/components/EmptyState.vue'
import Icon from '@/components/Icon.vue'
import SmsList from '@/components/SmsList.vue'
import SendSmsDialog from '@/components/SendSmsDialog.vue'
import { apiGet, ApiError } from '@/api/client'
import type { PublicNumber, PublicSms, PublicSmsResponse, SmsSendQuota } from '@/api/types'
import { canShowSendEntry } from '@/utils/outbox'
import { normalizeQuota } from '@/utils/dial'
import { useSiteAuthStore } from '@/stores/siteAuth'
import { countryLabel } from '@/utils/candidates'
import { formatPhone } from '@/utils/format'
import { dateTime, fullTime } from '@/utils/time'

const route = useRoute()
const router = useRouter()
const auth = useSiteAuthStore()
const slug = encodeURIComponent(String(route.params.slug ?? ''))
const path = `/public/numbers/${slug}`
const detail = ref<PublicNumber | null>(null)
const items = ref<PublicSms[]>([])
const total = ref(0)
const metadataLoading = ref(false)
const notFound = ref(false)
const detailError = ref('')
const smsError = ref('')
const fetchTime = ref<string | null>(null)
let live = true
let smsLoading = false
let smsTimer: ReturnType<typeof setTimeout> | null = null
let detailTicket = 0
let smsTicket = 0
const showSend = ref(false)
const sendQuota = ref<SmsSendQuota | null>(null)
const canSend = ref(false)

async function requireLogin(): Promise<boolean> {
  if (await auth.me(false)) return true
  await router.push({ name: 'siteLogin', query: { next: route.fullPath } })
  return false
}
async function openSend() {
  if (!await requireLogin()) return
  try {
    const info = await apiGet<{ can_send: boolean; sms_send_quota: SmsSendQuota | null }>(
      `/site/public-numbers/${slug}/send-info`)
    sendQuota.value = normalizeQuota(info.sms_send_quota)
  } catch { sendQuota.value = null }
  showSend.value = true
}
async function openOutbox() {
  if (!await requireLogin()) return
  await router.push({ name: 'siteMe', query: { tab: 'outbox' } })
}
function onSent() { void auth.me(true) }

function markUnavailable() {
  notFound.value = true
  detail.value = null
  items.value = []
  total.value = 0
  fetchTime.value = null
}
async function loadDetail() {
  if (metadataLoading.value || !live) return
  const ticket = ++detailTicket
  metadataLoading.value = true
  detailError.value = ''
  try {
    const data = await apiGet<PublicNumber>(path)
    if (live && ticket === detailTicket) { detail.value = data; canSend.value = canShowSendEntry(data) }
  } catch (err) {
    if (!live || ticket !== detailTicket) return
    if (err instanceof ApiError && err.status === 404) markUnavailable()
    else detailError.value = err instanceof ApiError ? err.message : '无法读取号码资料。'
  } finally { if (ticket === detailTicket) metadataLoading.value = false }
}

function scheduleSms(delaySeconds: number) {
  if (!live || notFound.value) return
  if (smsTimer) clearTimeout(smsTimer)
  const delay = Math.min(60, Math.max(3, delaySeconds || 10)) * 1000
  smsTimer = setTimeout(() => { void loadSms() }, delay)
}
async function loadSms() {
  if (!live || notFound.value || smsLoading) return
  const ticket = ++smsTicket
  smsLoading = true
  smsError.value = ''
  try {
    const data = await apiGet<PublicSmsResponse>(`${path}/sms`, { limit: 50 })
    if (!live || ticket !== smsTicket) return
    if (detail.value && data.number.expire_at !== undefined) {
      const { expire_at, days_left, remaining_seconds, expired, expiring_soon } = data.number
      detail.value = { ...detail.value, expire_at, days_left: days_left ?? null, remaining_seconds, expired, expiring_soon }
    }
    items.value = data.items
    total.value = data.total ?? data.items.length
    fetchTime.value = data.fetched_at
    // 后台刷新在途时先拿到的是旧快照，必须短间隔重拉，否则新短信
    // 已入库页面也不显示；刷新完成后按后端节流间隔继续守候新短信。
    scheduleSms(data.refreshing ? 3 : (data.next_refresh_after || 10))
  } catch (err) {
    if (!live || ticket !== smsTicket) return
    if (err instanceof ApiError && err.status === 404) markUnavailable()
    else { smsError.value = err instanceof ApiError ? err.message : '暂时无法读取短信。'; scheduleSms(15) }
  } finally { if (ticket === smsTicket) smsLoading = false }
}
function retryDetail() { void loadDetail().then(() => { if (!notFound.value && detail.value) void loadSms() }) }
function retrySms() { void loadSms() }

onMounted(async () => {
  await loadDetail()
  if (!notFound.value) await loadSms()
})
onUnmounted(() => { live = false; if (smsTimer) clearTimeout(smsTimer) })
</script>

<style scoped>
.inbox-page { display: grid; justify-items: stretch; gap: 12px; max-width: 860px; margin-inline: auto; width: 100%; }
.back { justify-self: start; padding-inline: 0 12px; color: var(--ink-2); }
.inbox-header {
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px 16px;
  padding: 14px 16px; border: 1px solid var(--line); border-radius: var(--r-lg);
  background: var(--surface); box-shadow: var(--sh-1);
}
.inbox-identity { min-width: 0; }
.header-actions { display: flex; flex-wrap: wrap; gap: 8px; }
.inbox-header h1 { font-weight: 720; font-size: clamp(1.35rem, 3.4vw, 1.9rem); line-height: 1.16; margin-top: 6px; letter-spacing: -.04em; overflow-wrap: anywhere; }
.inbox-label { display: flex; flex-wrap: wrap; align-items: center; gap: 7px 14px; color: var(--ink-3); margin-top: 9px; overflow-wrap: anywhere; }
.inbox-grid { display: grid; gap: 10px; }
.message-ledger { display: grid; gap: 12px; min-width: 0; }
.toolbar { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 6px 14px; }

.item-count { margin-left: 4px; color: var(--edition); font-size: var(--fs-13); }
.auto-note { color: var(--ink-3); font-size: var(--fs-12); }
.waiting { display: flex; align-items: center; gap: 10px; color: var(--ink-3); }
.retry { margin-left: auto; }
@media (max-width: 740px) {
  .inbox-page { gap: 11px; }
  .inbox-header { padding: 11px 12px; gap: 8px 10px; border-radius: 14px; }
  .inbox-header h1 { font-size: 1.28rem; margin-top: 0; }
  .inbox-label { margin-top: 5px; }
  .inbox-grid { grid-template-columns: minmax(0, 1fr); gap: 12px; }
  .message-ledger { gap: 8px; }
}
</style>

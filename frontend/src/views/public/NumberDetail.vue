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
          <p class="eyebrow accent">SMS INBOX <span aria-hidden="true">/</span> {{ detail?.country_code || '收件箱' }}</p>
          <h1 :class="detail ? 'mono' : 'display-type'">{{ detail ? formatPhone(detail.phone_number, detail.phone_display) : '号码收件箱' }}</h1>
          <div v-if="detail" class="inbox-label">
            <p v-if="detail.label">{{ detail.label }}</p>
            <DaysLeft :days-left="detail.days_left" :expire-at="detail.expire_at" :remaining-seconds="detail.remaining_seconds"
              :expired="detail.expired" :expiring-soon="detail.expiring_soon" />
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
            <div>
              <p class="eyebrow">MESSAGES</p>
              <h2 id="inbox-title" class="section-title">收到的短信 <span v-if="fetchTime" class="item-count mono">{{ total }}</span></h2>
              <p v-if="items.length < total" class="auto-note range-note">最近 {{ items.length }} 条</p>
            </div>

          </header>
          <p id="refresh-note" class="auto-note">页面只显示已缓存的短信；每次打开时后台会检查一次新短信（间隔不低于 30 秒），稍后重新打开即可看到更新。</p>
          <p v-if="smsError" role="alert" class="notice bad"><Icon name="alert" :size="16" /><span>{{ smsError }}</span><button class="btn btn-outline btn-sm retry" type="button" @click="retrySms">重试</button></p>
          <SmsList v-if="fetchTime || !smsError" :items="items" :loading="!fetchTime && !smsError"
            empty-title="还没有短信" empty-hint="该号码暂未收到短信。" />
        </section>

        <aside class="inbox-facts" aria-labelledby="facts-title">
          <p class="eyebrow">LINE RECORD</p>
          <h2 id="facts-title" class="section-title">号码资料</h2>
          <dl class="facts">
            <div>
              <dt>国家 / 地区</dt>
              <dd>{{ detail.country_code ? countryLabel(detail.country_code) : '—' }}</dd>
            </div>
            <div v-if="detail.expire_at">
              <dt>到期时间（本机时间）</dt>
              <dd><time class="mono" :datetime="detail.expire_at">{{ fullTime(detail.expire_at, 'upstream') }}</time></dd>
            </div>
            <div>
              <dt>最近读取</dt>
              <dd class="fact-time"><time v-if="fetchTime" class="mono" :datetime="fetchTime">{{ dateTime(fetchTime) }}</time>
                <span v-else>尚未读取</span></dd>
            </div>
          </dl>
        </aside>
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
  } catch (err) {
    if (!live || ticket !== smsTicket) return
    if (err instanceof ApiError && err.status === 404) markUnavailable()
    else smsError.value = err instanceof ApiError ? err.message : '暂时无法读取短信。'
  } finally { if (ticket === smsTicket) smsLoading = false }
}
function retryDetail() { void loadDetail().then(() => { if (!notFound.value && detail.value) void loadSms() }) }
function retrySms() { void loadSms() }

onMounted(async () => {
  await loadDetail()
  if (!notFound.value) await loadSms()
})
onUnmounted(() => { live = false })
</script>

<style scoped>
.inbox-page { display: grid; justify-items: stretch; gap: clamp(15px, 2.5vw, 30px); }
.back { justify-self: start; padding-inline: 0 12px; color: var(--ink-2); }
.inbox-header {
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px 18px;
  padding: clamp(18px, 3vw, 30px); border: 1px solid var(--desk); border-radius: var(--r-xl);
  color: var(--desk-ink); --focus-color: var(--desk-signal);
  background:
    radial-gradient(420px 200px at 100% -40%, var(--desk-soft), transparent 65%),
    radial-gradient(var(--desk-line) 1px, transparent 1px) 0 0 / 20px 20px,
    var(--desk);
  box-shadow: var(--sh-2);
}
.inbox-header .eyebrow { color: var(--desk-signal); }
.inbox-header .inbox-label { color: var(--desk-dim); }
.inbox-header :deep(.btn) { color: var(--desk-signal); border-color: var(--desk-line); background: color-mix(in srgb, var(--desk-soft) 55%, transparent); }
.inbox-header :deep(.btn:hover) { background: var(--desk-soft); }
.inbox-identity { min-width: 0; }
.header-actions { display: flex; flex-wrap: wrap; gap: 8px; }
.inbox-header h1 { font-weight: 720; font-size: clamp(1.56rem, 5vw, 3.15rem); line-height: 1.16; margin-top: 6px; letter-spacing: -.04em; overflow-wrap: anywhere; }
.inbox-label { display: flex; flex-wrap: wrap; align-items: center; gap: 7px 14px; color: var(--ink-3); margin-top: 9px; overflow-wrap: anywhere; }
.inbox-grid { display: grid; grid-template-columns: minmax(0, 1fr) minmax(245px, 300px); align-items: start; gap: clamp(16px, 3vw, 42px); }
.message-ledger { display: grid; gap: 12px; min-width: 0; }
.toolbar { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 6px 14px; }
.toolbar h2, .inbox-facts h2 { margin-top: 4px; }
.auto-note { margin-top: -6px; }
.auto-note span { display: block; }
.range-note { margin-top: 2px; }
.item-count { margin-left: 4px; color: var(--edition); font-size: var(--fs-13); }
.inbox-facts { position: sticky; top: 92px; padding: clamp(14px, 2vw, 22px); background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-lg); box-shadow: var(--sh-1); min-width: 0; }
@media (max-width: 740px) { .inbox-facts { position: static; } }
.facts { margin-block: 14px 7px; }
.facts > div { display: grid; gap: 5px; padding-block: 9px; border-top: 1px solid var(--line); }
.facts dt, .auto-note { color: var(--ink-3); font-size: var(--fs-12); }
.facts dd { overflow-wrap: anywhere; }
.fact-time { display: flex; align-items: center; gap: 8px; }
.waiting { display: flex; align-items: center; gap: 10px; color: var(--ink-3); }
.retry { margin-left: auto; }
@media (max-width: 740px) {
  .inbox-page { gap: 11px; }
  .inbox-header { padding: 13px 14px; gap: 9px 12px; border-radius: 15px; }
  .inbox-header h1 { font-size: 1.42rem; margin-top: 3px; }
  .inbox-label { margin-top: 5px; }
  .inbox-grid { grid-template-columns: minmax(0, 1fr); gap: 12px; }
  .message-ledger { gap: 8px; }
  .inbox-facts { padding: 11px 12px; }
  .facts > div { padding-block: 6px; gap: 3px; }
  .facts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); column-gap: 12px; }
  .facts > div:last-child { grid-column: 1 / -1; }
}
</style>

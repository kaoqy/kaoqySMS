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
        <CopyButton v-if="detail" :text="detail.phone_number" label="复制号码" variant="outline" />
      </header>

      <p v-if="detailError" class="notice bad" role="alert"><Icon name="alert" :size="16" />{{ detailError }}
        <button type="button" class="btn btn-outline btn-sm retry" :disabled="metadataLoading" @click="loadDetail">重试</button>
      </p>
      <p v-else-if="!detail" class="waiting" role="status"><span class="spin" aria-hidden="true" />正在读取号码…</p>

      <div v-if="detail" class="inbox-grid">
        <section class="message-ledger" aria-labelledby="inbox-title">
          <header class="toolbar">
            <div>
              <p class="eyebrow">MESSAGES</p>
              <h2 id="inbox-title" class="section-title">收到的短信 <span v-if="fetchTime" class="item-count mono">{{ total }}</span></h2>
              <p v-if="items.length < total" class="auto-note range-note">最近 {{ items.length }} 条</p>
            </div>
            <div class="toolbar-actions">
              <label class="auto-choice"><input v-model="auto" type="checkbox" aria-describedby="refresh-note" /><span>自动刷新</span></label>
              <RefreshButton :wait-seconds="seconds" :loading="inFlight" label="刷新短信" @refresh="loadSms" />
            </div>
          </header>
          <p id="refresh-note" class="auto-note">公开号码按需查询上游（最快每 40 秒一次），其余时间读取已缓存短信。<span v-if="auto">通常每 {{ pollEvery }} 秒读取一次，页面隐藏时暂停。</span></p>
          <p v-if="limited" role="status" class="notice warn">
            <Icon name="clock" :size="16" />触发刷新频率限制。{{ auto ? '倒计时结束后会自动重试。' : '倒计时结束后可手动重试。' }}
          </p>
          <p v-else-if="smsError" role="alert" class="notice bad"><Icon name="alert" :size="16" />{{ smsError }}</p>
          <SmsList v-if="fetchTime || (!smsError && !limited)" :items="items" :loading="!fetchTime && (inFlight || waitingInitial)"
            empty-title="还没有短信" empty-hint="该号码暂未收到短信。你可以刷新收件箱查看最新记录。" />
        </section>

        <aside class="inbox-facts" aria-labelledby="facts-title">
          <p class="eyebrow">LINE RECORD</p>
          <h2 id="facts-title" class="section-title">号码资料</h2>
          <dl class="facts">
            <div>
              <dt>国家 / 地区</dt>
              <dd class="mono">{{ detail.country_code || '—' }}</dd>
            </div>
            <div v-if="detail.expire_at">
              <dt>到期时间（本机时区）</dt>
              <dd><time class="mono" :datetime="detail.expire_at">{{ fullTime(detail.expire_at, 'upstream') }}</time></dd>
            </div>
            <div>
              <dt>最近读取</dt>
              <dd class="fact-time"><time v-if="fetchTime" class="mono" :datetime="fetchTime">{{ dateTime(fetchTime) }}</time>
                <span v-else>尚未读取</span><span v-if="cached" class="chip">缓存</span></dd>
            </div>
          </dl>
        </aside>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import CopyButton from '@/components/CopyButton.vue'
import DaysLeft from '@/components/DaysLeft.vue'
import EmptyState from '@/components/EmptyState.vue'
import Icon from '@/components/Icon.vue'
import RefreshButton from '@/components/RefreshButton.vue'
import SmsList from '@/components/SmsList.vue'
import { apiGet, ApiError } from '@/api/client'
import type { PublicNumber, PublicSms, PublicSmsResponse } from '@/api/types'
import { formatPhone } from '@/utils/format'
import { dateTime, fullTime } from '@/utils/time'
import { useRefreshGate } from '@/utils/useRefreshGate'

const slug = encodeURIComponent(String(useRoute().params.slug ?? ''))
const path = `/public/numbers/${slug}`
const detail = ref<PublicNumber | null>(null)
const items = ref<PublicSms[]>([])
const total = ref(0)
const metadataLoading = ref(false)
const waitingInitial = ref(true)
const auto = ref(false)
const notFound = ref(false)
const detailError = ref('')
const smsError = ref('')
const fetchTime = ref<string | null>(null)
const cached = ref(false)
const pollEvery = ref(10)
const { inFlight, limited, seconds, until, begin, defer, end } = useRefreshGate('inbox')
let live = true
let timer: number | undefined

function markUnavailable() {
  notFound.value = true
  waitingInitial.value = false
  auto.value = false
  detail.value = null
  items.value = []
  total.value = 0
  fetchTime.value = null
}
async function loadDetail() {
  if (metadataLoading.value || !live) return
  metadataLoading.value = true
  detailError.value = ''
  try {
    const data = await apiGet<PublicNumber>(path)
    if (live) detail.value = data
  } catch (err) {
    if (!live) return
    if (err instanceof ApiError && err.status === 404) markUnavailable()
    else detailError.value = err instanceof ApiError ? err.message : '无法读取号码资料，请重试。'
  } finally { metadataLoading.value = false }
}

async function loadSms() {
  if (!live || !detail.value || notFound.value || !begin()) return
  waitingInitial.value = false
  smsError.value = ''
  try {
    const data = await apiGet<PublicSmsResponse>(`${path}/sms`, { limit: 50 })
    const delay = data.next_refresh_after
    const next = Number.isFinite(delay) ? Math.max(10, Math.ceil(delay)) : 10
    defer(next)
    if (!live) return
    pollEvery.value = next
    if (detail.value && data.number.expire_at !== undefined) {
      const { expire_at, days_left, remaining_seconds, expired, expiring_soon } = data.number
      detail.value = { ...detail.value, expire_at, days_left: days_left ?? null, remaining_seconds, expired, expiring_soon }
    }
    items.value = data.items
    total.value = data.total ?? data.items.length
    cached.value = data.cached
    fetchTime.value = data.fetched_at
  } catch (err) {
    if (err instanceof ApiError && (err.status === 429 || err.code === 'RATE_LIMITED')) {
      defer(err.retryAfter ?? 60, true)
    } else if (err instanceof ApiError && err.status === 404) {
      if (live) markUnavailable()
    } else {
      defer(Math.max(15, pollEvery.value))
      if (live) smsError.value = err instanceof ApiError ? err.message : '暂时无法读取短信，请稍后重试。'
    }
  } finally { end() }
}

function schedule() {
  window.clearTimeout(timer)
  if (!live || (!auto.value && !waitingInitial.value) || !detail.value || inFlight.value || document.hidden) return
  const wait = Math.max(0, until.value - Date.now())
  timer = window.setTimeout(() => {
    if (!live || document.hidden || (!auto.value && !waitingInitial.value)) return
    if (Date.now() < until.value) schedule()
    else void loadSms()
  }, Math.min(wait, 2_147_000_000))
}
watch([auto, detail, until, inFlight], schedule, { flush: 'post' })
onMounted(() => {
  document.addEventListener('visibilitychange', schedule)
  void loadDetail()
})
onUnmounted(() => {
  live = false
  window.clearTimeout(timer)
  document.removeEventListener('visibilitychange', schedule)
})
</script>

<style scoped>
.inbox-page { display: grid; justify-items: stretch; gap: clamp(15px, 2.5vw, 30px); }
.back { justify-self: start; padding-inline: 0 12px; color: var(--ink-2); }
.inbox-header { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px 18px; padding-bottom: clamp(16px, 2.6vw, 26px); border-bottom: 1px solid var(--line-strong); }
.inbox-identity { min-width: 0; }
.inbox-header h1 { font-weight: 720; font-size: clamp(1.56rem, 5vw, 3.15rem); line-height: 1.16; margin-top: 6px; letter-spacing: -.04em; overflow-wrap: anywhere; }
.inbox-label { display: flex; flex-wrap: wrap; align-items: center; gap: 7px 14px; color: var(--ink-3); margin-top: 9px; overflow-wrap: anywhere; }
.inbox-grid { display: grid; grid-template-columns: minmax(0, 1fr) minmax(245px, 300px); align-items: start; gap: clamp(16px, 3vw, 42px); }
.message-ledger { display: grid; gap: 12px; min-width: 0; }
.toolbar, .toolbar-actions { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 6px 14px; }
.toolbar h2, .inbox-facts h2 { margin-top: 4px; }
.auto-note { margin-top: -6px; }
.auto-note span { display: block; }
.range-note { margin-top: 2px; }
.item-count { margin-left: 4px; color: var(--edition); font-size: var(--fs-13); }
.inbox-facts { padding: clamp(14px, 2vw, 22px); background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-lg); min-width: 0; }
.facts { margin-block: 14px 7px; }
.facts > div { display: grid; gap: 5px; padding-block: 9px; border-top: 1px solid var(--line); }
.facts dt, .auto-note { color: var(--ink-3); font-size: var(--fs-12); }
.facts dd { overflow-wrap: anywhere; }
.fact-time { display: flex; align-items: center; gap: 8px; }
.auto-choice { display: flex; width: fit-content; align-items: center; min-height: 44px; gap: 8px; cursor: pointer; }
.auto-choice input { width: 17px; height: 17px; margin: 0; accent-color: var(--acc); }
.waiting { display: flex; align-items: center; gap: 10px; color: var(--ink-3); }
.retry { margin-left: auto; }
@media (max-width: 740px) {
  .inbox-grid { grid-template-columns: minmax(0, 1fr); }
  .facts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); column-gap: 12px; }
  .facts > div:last-child { grid-column: 1 / -1; }
}
</style>

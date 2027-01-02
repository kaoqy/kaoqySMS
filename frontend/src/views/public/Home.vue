<template>
  <div class="directory-page">
    <section class="masthead" aria-labelledby="directory-title">
      <div class="mast-copy">
        <p class="mast-kicker mono"><span aria-hidden="true" /> SIGNAL DESK <span class="slash" aria-hidden="true">/</span> 01</p>
        <h1 id="directory-title" class="display-type">公开号码目录</h1>
        <p>查看管理员已公开的号码、服务有效期和收到的短信。</p>
        <a href="#number-ledger" class="mast-action" @click.prevent="ledger?.focus()">浏览号码 <Icon name="arrowRight" :size="18" /></a>
      </div>
      <figure class="mast-figure" aria-hidden="true">
        <SignalArtwork />
        <figcaption class="mono">FIG. 01 <span>·</span> INBOUND SIGNAL</figcaption>
      </figure>
    </section>

    <dl class="overview">
      <div><dt>公开号码</dt><dd class="mono">{{ loaded ? numbers.length : '—' }}</dd></div>
      <div><dt>公开短信</dt><dd class="mono">{{ loaded ? totalSms : '—' }}</dd></div>
      <div><dt>目录更新</dt><dd class="mono at" :title="updatedAt ? fullTime(updatedAt) : undefined">{{ dateTime(updatedAt) }}</dd></div>
    </dl>

    <p v-if="mineError" class="notice bad" role="alert">
      <Icon name="alert" :size="16" /><span>{{ mineError }}</span>
      <button class="btn btn-outline btn-sm" type="button" @click="retryMine">重试读取私有号码</button>
    </p>
    <section v-if="mine.length" id="my-numbers" class="my-lines" aria-labelledby="my-lines-title">
      <header class="ledger-head my-head">
        <div>
          <p class="eyebrow accent">MY LINES</p>
          <h2 id="my-lines-title" class="section-title">我的私有号码 <span class="mono count-badge">{{ mine.length }}</span></h2>
          <p class="my-note">只对你可见；点「进入收件箱」查看归属期间的短信。</p>
        </div>
        <RouterLink to="/me" class="btn btn-outline btn-sm">我的工作台 <Icon name="arrowRight" :size="14" /></RouterLink>
      </header>
      <div class="my-grid">
        <article v-for="line in mine" :key="line.id" class="my-card">
          <header><span class="country-chip"><span class="live-dot" aria-hidden="true" />{{ line.country_code ? countryLabel(line.country_code) : '—' }}</span><span class="private-badge">私有</span></header>
          <h3 class="mono">{{ formatPhone(line.phone_number, line.phone_display) }}</h3>
          <p v-if="line.label" class="faint my-label">{{ line.label }}</p>
          <div class="my-expiry">
            <DaysLeft :days-left="line.days_left" :expire-at="line.expire_at" :remaining-seconds="line.remaining_seconds"
              :expired="line.expired || !line.entitlement_active" />
            <span class="faint"><strong class="mono">{{ line.sms_count }}</strong> 条短信</span>
          </div>
          <footer>
            <CopyButton :text="line.phone_number" label="复制号码" size="sm" />
            <RouterLink :to="{ name: 'siteMe' }" class="btn btn-primary btn-sm">进入收件箱 <Icon name="arrowRight" :size="14" /></RouterLink>
          </footer>
        </article>
      </div>
    </section>

    <section id="number-ledger" ref="ledger" tabindex="-1" aria-labelledby="ledger-title">
      <header class="ledger-head">
        <div>
          <p class="eyebrow accent">NUMBER INDEX</p>
          <h2 id="ledger-title" class="section-title">号码清单 <span v-if="loaded" class="mono count-badge">{{ filtered.length }}</span></h2>
        </div>
        <div class="searchbar">
          <AppInput v-model="query" type="search" icon="search" placeholder="搜索号码、标签或国家" aria-label="搜索号码" />
        </div>
      </header>

      <div v-if="loaded && numbers.length" class="country-filters" role="group" aria-label="按国家筛选号码">
        <button type="button" :class="{ active: country === '' }" :aria-pressed="country === ''" @click="country = ''">全部 <span class="mono">{{ numbers.length }}</span></button>
        <button v-for="item in countryOptions" :key="item.code" type="button" :class="{ active: country === item.code }"
          :aria-pressed="country === item.code" @click="country = country === item.code ? '' : item.code">
          {{ item.label }} <span class="mono">{{ item.count }}</span>
        </button>
      </div>
      <p v-if="error" class="notice bad" role="alert"><Icon name="alert" :size="17" /><span>{{ error }}</span><button class="btn btn-outline btn-sm" type="button" @click="retry">重试</button></p>
      <SkeletonRows v-if="!loaded && !error && loading" :rows="4" label="正在读取号码目录" />
      <EmptyState v-else-if="loaded && numbers.length === 0" icon="inbox" title="暂无公开号码"
        hint="管理员主动公开仍在有效期内的号码后，它们才会出现在这里。">
        <template #action><RouterLink class="btn btn-outline btn-sm" to="/admin">进入管理后台</RouterLink></template>
      </EmptyState>
      <EmptyState v-else-if="loaded && filtered.length === 0" icon="search" title="未找到匹配的号码" hint="试试部分号码、标签或国家代码。">
        <template #action><button class="btn btn-outline btn-sm" type="button" @click="clearQuery">清除搜索</button></template>
      </EmptyState>
      <div v-else-if="filtered.length" class="number-grid">
        <article v-for="n in filtered" :key="n.slug" class="number-card" :class="{ expiring: n.expiring_soon, expired: n.expired }">
          <header class="card-top">
            <span class="country-chip"><span class="live-dot" aria-hidden="true" />{{ n.country_code ? countryLabel(n.country_code) : '—' }}</span>
            <span class="signal-bars" aria-hidden="true"><i /><i /><i /><i /></span>
            <span class="public-badge">{{ n.expired ? '已到期' : n.expiring_soon ? '即将到期' : '公开收件' }}</span>
          </header>
          <RouterLink class="phone mono" :to="{ name: 'number', params: { slug: n.slug } }"
            :aria-label="`查看 ${formatPhone(n.phone_number, n.phone_display)} 的短信`">{{ formatPhone(n.phone_number, n.phone_display) }}</RouterLink>
          <p class="card-label">{{ n.label || '公开号码 · 可查看收到的短信' }}</p>
          <dl class="card-meta">
            <div><dt>剩余有效期</dt><dd><DaysLeft :days-left="n.days_left" :expire-at="n.expire_at" :remaining-seconds="n.remaining_seconds"
              :expired="n.expired" :expiring-soon="n.expiring_soon" :flag="false" /></dd></div>
            <div><dt>短信</dt><dd><strong class="mono">{{ n.sms_count }}</strong> 条</dd></div>
            <div><dt>最近短信</dt><dd>{{ n.last_sms_at ? relativeTime(n.last_sms_at) : '暂无' }}</dd></div>
          </dl>
          <p v-if="n.expire_at" class="expire-line"><Icon name="clock" :size="14" /><time :datetime="n.expire_at" :title="fullTime(n.expire_at, 'upstream')">{{ dateTime(n.expire_at, 'upstream') }} 到期</time></p>
          <footer class="card-actions">
            <CopyButton :text="n.phone_number" label="复制号码" />
            <RouterLink class="btn btn-primary btn-sm read-link" :to="{ name: 'number', params: { slug: n.slug } }">
              查看短信 <Icon name="arrowRight" :size="14" />
            </RouterLink>
          </footer>
        </article>
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import AppInput from '@/components/AppInput.vue'
import CopyButton from '@/components/CopyButton.vue'
import DaysLeft from '@/components/DaysLeft.vue'
import EmptyState from '@/components/EmptyState.vue'
import SkeletonRows from '@/components/SkeletonRows.vue'
import Icon from '@/components/Icon.vue'
import SignalArtwork from '@/components/SignalArtwork.vue'
import { apiGet, ApiError } from '@/api/client'
import type { PublicNumber, PublicNumbersResponse } from '@/api/types'
import type { SiteNumber } from '@/api/siteTypes'
import { useSiteAuthStore } from '@/stores/siteAuth'
import { countryLabel } from '@/utils/candidates'
import { formatPhone } from '@/utils/format'
import { dateTime, fullTime, relativeTime } from '@/utils/time'

const site = useSiteAuthStore()
const mine = ref<SiteNumber[]>([])
const mineError = ref('')
const numbers = ref<PublicNumber[]>([])
const updatedAt = ref<string | null>(null)
const loaded = ref(false)
const loading = ref(true)
const error = ref('')
const query = ref('')
const country = ref('')
const ledger = ref<HTMLElement | null>(null)
let live = true
let requestTicket = 0
const totalSms = computed(() => numbers.value.reduce((sum, n) => sum + n.sms_count, 0))
const countryOptions = computed(() => {
  const counts = new Map<string, number>()
  for (const n of numbers.value) if (n.country_code) counts.set(n.country_code, (counts.get(n.country_code) ?? 0) + 1)
  return [...counts].map(([code, count]) => ({ code, count, label: countryLabel(code) }))
})
const filtered = computed(() => {
  const pool = country.value ? numbers.value.filter(n => n.country_code === country.value) : numbers.value
  const q = query.value.trim().toLowerCase()
  if (!q) return pool
  const digits = q.replace(/[+()（）.\s-]/g, '')
  return pool.filter(n => [formatPhone(n.phone_number, n.phone_display), n.label ?? '', n.country_code, countryLabel(n.country_code)].some(s => s.toLowerCase().includes(q)) ||
    (/^\d+$/.test(digits) && n.phone_number.replace(/\D/g, '').includes(digits)))
})
function clearQuery() {
  query.value = ''
  country.value = ''
  ledger.value?.querySelector('input')?.focus()
}
async function load(force = false) {
  const ticket = ++requestTicket
  loading.value = true
  error.value = ''
  try {
    const data = await apiGet<PublicNumbersResponse>('/public/numbers', undefined, { cacheTtlMs: force ? 0 : 20_000 })
    if (!live || ticket !== requestTicket) return
    numbers.value = data.items
    updatedAt.value = data.updated_at
    loaded.value = true
  } catch (err) {
    if (!live || ticket !== requestTicket) return
    error.value = err instanceof ApiError ? err.message : '暂时无法读取目录，请稍后重试。'
  } finally {
    if (live && ticket === requestTicket) loading.value = false
  }
}
let mineLoading = false
let mineTicket = 0
async function loadMine(force = false) {
  if (!live) return
  const username = site.username
  if (!username || site.needsPassword) {
    mineTicket++
    mineLoading = false
    mine.value = []
    mineError.value = ''
    return
  }
  if (!force && mineLoading) return
  const ticket = ++mineTicket
  mineLoading = true
  mineError.value = ''
  try {
    const data = await apiGet<{ items: SiteNumber[] }>('/site/my/numbers', { size: 50 })
    if (live && ticket === mineTicket && site.username === username) mine.value = data.items
  } catch (err) {
    if (!live || ticket !== mineTicket) return
    if (err instanceof ApiError && [401, 403].includes(err.status)) mine.value = []
    mineError.value = '暂时无法读取私有号码，请重试。'
  } finally {
    if (ticket === mineTicket) mineLoading = false
  }
}
function retryMine() { void loadMine(true) }
function retry() { void load(true) }
watch(() => [site.username, site.needsPassword], () => {
  mineTicket++
  mine.value = []
  mineError.value = ''
  mineLoading = false
  void loadMine()
}, { flush: 'sync' })
onMounted(async () => { await site.me(false); await Promise.all([load(), loadMine()]) })
onUnmounted(() => { live = false; requestTicket++; mineTicket++ })
</script>

<style scoped>
.directory-page { display: grid; gap: clamp(14px, 2.4vw, 26px); }
.masthead {
  position: relative; display: grid; grid-template-columns: minmax(0, 1.4fr) minmax(0, 1fr); align-items: center;
  min-height: 176px; border-radius: var(--r-lg); overflow: hidden; background: var(--desk); color: var(--desk-ink);
  padding: clamp(16px, 2vw, 22px) clamp(18px, 3.6vw, 42px); gap: 18px; --focus-color: var(--desk-signal);
}
.mast-copy { min-width: 0; }
.mast-kicker { display: flex; align-items: center; gap: 9px; color: var(--desk-signal); letter-spacing: .16em; font-size: var(--fs-11); font-weight: 600; }
.mast-kicker > span:first-child { width: 7px; height: 7px; background: var(--desk-orange); }
.slash { color: var(--desk-dim); }
h1 { font-size: clamp(1.9rem, 4.2vw, 3.4rem); margin: 10px 0 8px; }
.mast-copy > p:not(.mast-kicker) { color: var(--desk-dim); max-width: 31em; }
.mast-action { margin-top: 15px; display: inline-flex; min-height: 44px; align-items: center; gap: 14px; padding: 5px 13px; color: var(--desk-signal); border: 1px solid var(--desk-line); border-radius: var(--r-sm); font-weight: 650; }
.mast-action:hover { background: var(--desk-soft); }
.mast-figure { width: min(100%, 218px); justify-self: end; }
.mast-figure figcaption { display: flex; justify-content: end; gap: 8px; margin: -4px 6% 0; color: var(--desk-dim); font-size: var(--fs-10); letter-spacing: .11em; }
.mast-figure figcaption span { color: var(--desk-orange); }
.overview { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) minmax(0, 1.25fr); gap: 10px; }
.overview > div { display: grid; gap: 3px; align-content: start; min-width: 0; padding: 11px clamp(11px, 1.8vw, 18px); border: 1px solid var(--line); border-radius: var(--r-lg); background: var(--surface); box-shadow: var(--sh-1); }
.overview dt { color: var(--ink-3); font-size: var(--fs-12); }
.overview dd { font-size: clamp(1.2rem, 2.2vw, 1.65rem); line-height: 1.15; font-weight: 600; overflow-wrap: anywhere; }
.overview .at { font-size: clamp(.76rem, 1.7vw, 1.22rem); margin-top: 3px; }
.ledger-head { display: flex; justify-content: space-between; align-items: end; flex-wrap: wrap; gap: 10px 18px; margin-bottom: 10px; }
.ledger-head h2 { margin-top: 3px; }
.count-badge { color: var(--edition); font-size: var(--fs-13); margin-left: 5px; }
.searchbar { display: flex; align-items: stretch; gap: 8px; min-width: 0; }
.searchbar :deep(.inp) { min-width: 0; width: min(35vw, 270px); background: var(--surface); }
.notice + .ledger, .notice + .notice { margin-top: 12px; }
.country-filters { display: flex; flex-wrap: wrap; gap: 6px; margin: -2px 0 11px; }
.country-filters button {
  display: inline-flex; align-items: center; gap: 7px; min-height: 36px; padding: 4px 11px;
  border: 1px solid var(--line); border-radius: var(--r-full); background: var(--surface);
  color: var(--ink-2); font-size: var(--fs-12); font-weight: 650; cursor: pointer;
}
.country-filters button span { color: var(--ink-3); font-size: var(--fs-11); }
.country-filters button:hover { border-color: var(--acc-line); color: var(--acc); }
.country-filters button.active { border-color: var(--acc); background: var(--acc); color: var(--on-acc); }
.country-filters button.active span { color: inherit; opacity: .78; }
.number-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.number-card {
  position: relative; display: grid; gap: 7px; min-width: 0; padding: 14px; overflow: hidden;
  border: 1px solid var(--line); border-radius: 16px; background:
    radial-gradient(420px 180px at 100% -20%, var(--acc-soft), transparent 62%), var(--surface);
  box-shadow: var(--sh-1); transition: transform var(--t), border-color var(--t), box-shadow var(--t);
}
.number-card::before { content: ''; position: absolute; inset: 0 auto 0 0; width: 3px; background: var(--acc); opacity: .75; }
.number-card.expiring::before { background: var(--warn); }
.number-card.expired { opacity: .72; }
.number-card.expired::before { background: var(--bad); }
.number-card:hover { transform: translateY(-2px); border-color: var(--acc-line); box-shadow: 0 14px 34px rgb(24 47 39 / 11%); }
.card-top { display: flex; align-items: center; gap: 9px; min-width: 0; }
.country-chip {
  display: inline-flex; align-items: center; gap: 7px; min-height: 28px; padding: 3px 10px;
  border-radius: var(--r-full); background: var(--acc-soft); color: var(--acc);
  font-size: var(--fs-11); font-weight: 720; white-space: nowrap;
}
.live-dot { width: 7px; height: 7px; border-radius: 50%; background: currentColor; box-shadow: 0 0 0 4px color-mix(in srgb, currentColor 16%, transparent); }
.signal-bars { display: inline-flex; align-items: end; gap: 2px; height: 14px; margin-left: auto; }
.signal-bars i { width: 3px; border-radius: 2px; background: var(--acc); opacity: .82; }
.signal-bars i:nth-child(1) { height: 5px; } .signal-bars i:nth-child(2) { height: 8px; }
.signal-bars i:nth-child(3) { height: 11px; } .signal-bars i:nth-child(4) { height: 14px; }
.public-badge, .private-badge { color: var(--ink-3); font-size: var(--fs-11); font-weight: 650; white-space: nowrap; }
.phone {
  display: block; min-width: 0; color: var(--ink-1); font-size: clamp(1.25rem, 2.2vw, 1.6rem);
  font-weight: 760; line-height: 1.18; letter-spacing: -.035em; overflow-wrap: anywhere;
}
.phone:hover { color: var(--acc); }
.card-label { color: var(--ink-2); font-size: var(--fs-13); overflow-wrap: anywhere; }
.card-meta {
  display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px;
  padding: 9px 11px; border: 1px solid var(--line); border-radius: var(--r-md); background: color-mix(in srgb, var(--muted-surface) 72%, transparent);
}
.card-meta div { display: grid; gap: 3px; min-width: 0; }
.card-meta dt { color: var(--ink-3); font-size: var(--fs-11); }
.card-meta dd { color: var(--ink-1); font-size: var(--fs-13); font-weight: 620; overflow-wrap: anywhere; }
.expire-line { display: flex; align-items: center; gap: 6px; color: var(--ink-3); font-size: var(--fs-12); }
.card-actions { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding-top: 1px; }
.read-link { min-height: 40px; padding-inline: 16px; border-radius: var(--r-full); }
.my-lines { display: grid; gap: 10px; }
.my-head { margin-bottom: 0; }
.my-note { color: var(--ink-3); font-size: var(--fs-12); margin-top: 4px; }
.my-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 258px), 1fr)); gap: 10px; }
.my-card {
  display: grid; gap: 7px; padding: 13px; min-width: 0;
  border: 1px solid var(--acc-line); border-radius: 16px; box-shadow: var(--sh-1);
  background: radial-gradient(360px 160px at 100% -20%, var(--acc-soft), transparent 62%), var(--surface);
}
.my-card header, .my-card footer { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 6px 10px; }
.my-card h3 { font-size: clamp(1.2rem, 2.1vw, 1.5rem); font-weight: 760; letter-spacing: -.03em; overflow-wrap: anywhere; }
.my-label { font-size: var(--fs-12); overflow-wrap: anywhere; }
.my-expiry { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 6px 10px; padding-block: 6px; border-block: 1px solid var(--acc-line); font-size: var(--fs-12); }
@media (max-width: 800px) { .number-grid { grid-template-columns: minmax(0, 1fr); } }
@media (max-width: 560px) {
  .directory-page { gap: 11px; }
  .masthead { grid-template-columns: minmax(0, 1fr); min-height: 0; gap: 4px; padding: 12px 14px; }
  .masthead h1 { font-size: 1.55rem; margin-block: 5px 4px; }
  .mast-action { min-height: 40px; margin-top: 9px; }
  .overview { gap: 7px; }
  .overview > div { padding: 8px 10px; border-radius: 12px; }
  .overview dd { font-size: 1.08rem; }
  .number-grid, .my-grid { gap: 8px; }
  .number-card, .my-card { padding: 11px 12px; gap: 5px; border-radius: 14px; }
  .phone { font-size: 1.18rem; }
  .my-card h3 { font-size: 1.12rem; }
  .card-meta { padding: 7px 9px; gap: 6px; }
  .read-link { min-height: 38px; padding-inline: 13px; }
  .country-filters button { min-height: 34px; padding: 3px 9px; }
  .mast-copy > p:not(.mast-kicker) { font-size: var(--fs-13); }
  .mast-figure { display: none; }
  .mast-action { margin-top: 12px; }
  .searchbar { width: 100%; }
  .searchbar :deep(.inp) { flex: 1 1 0; width: auto; }
}
</style>

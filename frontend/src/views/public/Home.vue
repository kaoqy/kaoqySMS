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
          <h2 id="my-lines-title" class="section-title">我的私有号码 <span class="mono result-count">{{ mine.length }}</span></h2>
          <p class="my-note">只对你可见；点「进入收件箱」查看归属期间的短信。</p>
        </div>
        <RouterLink to="/me" class="btn btn-outline btn-sm">用户中心 <Icon name="arrowRight" :size="14" /></RouterLink>
      </header>
      <div class="my-grid">
        <article v-for="line in mine" :key="line.id" class="my-card">
          <header><span class="country">{{ line.country_code || '—' }}</span><span class="faint mono">#{{ line.id }}</span></header>
          <h3 class="mono">{{ formatPhone(line.phone_number, line.phone_display) }}</h3>
          <p v-if="line.label" class="faint my-label">{{ line.label }}</p>
          <div class="my-expiry">
            <DaysLeft :days-left="line.days_left" :expire-at="line.expire_at" :remaining-seconds="line.remaining_seconds"
              :expired="line.expired || !line.entitlement_active" />
            <span class="faint"><strong class="mono">{{ line.sms_count }}</strong> 条短信</span>
          </div>
          <footer>
            <CopyButton :text="line.phone_number" label="复制号码" size="sm" />
            <RouterLink :to="{ name: 'siteMe' }" class="btn btn-outline btn-sm">进入收件箱</RouterLink>
          </footer>
        </article>
      </div>
    </section>

    <section id="number-ledger" ref="ledger" tabindex="-1" aria-labelledby="ledger-title">
      <header class="ledger-head">
        <div>
          <p class="eyebrow accent">NUMBER INDEX</p>
          <h2 id="ledger-title" class="section-title">号码清单 <span v-if="loaded" class="mono result-count">{{ filtered.length }}</span></h2>
        </div>
        <div class="searchbar">
          <AppInput v-model="query" type="search" icon="search" placeholder="搜索号码、标签或国家" aria-label="搜索号码" />
        </div>
      </header>

      <p v-if="error" class="notice bad" role="alert"><Icon name="alert" :size="17" /><span>{{ error }}</span><button class="btn btn-outline btn-sm" type="button" @click="retry">重试</button></p>
      <div v-if="!loaded && !error && loading" class="waiting directory-skeleton" role="status" aria-label="正在读取号码目录">
        <span class="sr-only">正在读取号码目录…</span>
        <div v-for="i in 4" :key="i" class="dir-skeleton-row" aria-hidden="true">
          <span class="skeleton skeleton-line short" />
          <span class="skeleton skeleton-line mid" />
          <span class="skeleton skeleton-line short" />
        </div>
      </div>
      <EmptyState v-else-if="loaded && numbers.length === 0" icon="inbox" title="暂无公开号码"
        hint="管理员主动公开仍在有效期内的号码后，它们才会出现在这里。">
        <template #action><RouterLink class="btn btn-outline btn-sm" to="/admin">进入管理后台</RouterLink></template>
      </EmptyState>
      <EmptyState v-else-if="loaded && filtered.length === 0" icon="search" title="未找到匹配的号码" hint="试试部分号码、标签或国家代码。">
        <template #action><button class="btn btn-outline btn-sm" type="button" @click="clearQuery">清除搜索</button></template>
      </EmptyState>
      <div v-else-if="filtered.length" class="ledger">
        <div class="columns" aria-hidden="true"><span>号码 / 标签</span><span>剩余有效期</span><span>短信</span><span>操作</span></div>
        <ul class="lines" role="list">
          <li v-for="n in filtered" :key="n.slug" class="number-line">
            <div class="identity">
              <span class="country" :title="n.country_code || '未知地区'"><Icon name="signal" :size="15" /><span class="mono">{{ n.country_code || '—' }}</span></span>
              <div class="identity-copy">
                <RouterLink class="phone mono" :to="{ name: 'number', params: { slug: n.slug } }">{{ formatPhone(n.phone_number, n.phone_display) }}</RouterLink>
                <p>{{ n.label || '未添加标签' }}</p>
              </div>
            </div>
            <div class="expiry">
              <span class="mobile-field">有效期</span>
              <DaysLeft :days-left="n.days_left" :expire-at="n.expire_at" :remaining-seconds="n.remaining_seconds"
                :expired="n.expired" :expiring-soon="n.expiring_soon" :flag="false" />
              <time v-if="n.expire_at" :datetime="n.expire_at" :title="fullTime(n.expire_at, 'upstream')">{{ dateTime(n.expire_at, 'upstream') }} 到期</time>
            </div>
            <div class="message-cell">
              <span class="mobile-field">短信</span>
              <p><strong class="mono">{{ n.sms_count }}</strong> 条</p>
              <time v-if="n.last_sms_at" :datetime="n.last_sms_at" :title="fullTime(n.last_sms_at)">{{ relativeTime(n.last_sms_at) }}</time>
              <span v-else class="record-note">暂无短信</span>
            </div>
            <div class="line-actions">
              <CopyButton :text="n.phone_number" label="复制号码" />
              <RouterLink class="btn btn-outline btn-sm read-link" :to="{ name: 'number', params: { slug: n.slug } }"
                :aria-label="`查看 ${formatPhone(n.phone_number, n.phone_display)} 的短信`">
                查看短信 <Icon name="arrowRight" :size="14" />
              </RouterLink>
            </div>
          </li>
        </ul>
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
import Icon from '@/components/Icon.vue'
import SignalArtwork from '@/components/SignalArtwork.vue'
import { apiGet, ApiError } from '@/api/client'
import type { PublicNumber, PublicNumbersResponse } from '@/api/types'
import type { SiteNumber } from '@/api/siteTypes'
import { useSiteAuthStore } from '@/stores/siteAuth'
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
const ledger = ref<HTMLElement | null>(null)
let live = true
let requestTicket = 0
const totalSms = computed(() => numbers.value.reduce((sum, n) => sum + n.sms_count, 0))
const filtered = computed(() => {
  const q = query.value.trim().toLowerCase()
  if (!q) return numbers.value
  const digits = q.replace(/[+()（）.\s-]/g, '')
  return numbers.value.filter(n => [formatPhone(n.phone_number, n.phone_display), n.label ?? '', n.country_code].some(s => s.toLowerCase().includes(q)) ||
    (/^\d+$/.test(digits) && n.phone_number.replace(/\D/g, '').includes(digits)))
})
function clearQuery() {
  query.value = ''
  ledger.value?.querySelector('input')?.focus()
}
async function load() {
  const ticket = ++requestTicket
  loading.value = true
  error.value = ''
  try {
    const data = await apiGet<PublicNumbersResponse>('/public/numbers')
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
function retry() { void load() }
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
.directory-page { display: grid; gap: clamp(20px, 3vw, 36px); }
.masthead {
  position: relative; display: grid; grid-template-columns: minmax(0, 1.4fr) minmax(0, 1fr); align-items: center;
  min-height: 218px; border-radius: var(--r-lg); overflow: hidden; background: var(--desk); color: var(--desk-ink);
  padding: clamp(19px, 2.2vw, 27px) clamp(20px, 4.5vw, 54px); gap: 22px; --focus-color: var(--desk-signal);
}
.mast-copy { min-width: 0; }
.mast-kicker { display: flex; align-items: center; gap: 9px; color: var(--desk-signal); letter-spacing: .16em; font-size: var(--fs-11); font-weight: 600; }
.mast-kicker > span:first-child { width: 7px; height: 7px; background: var(--desk-orange); }
.slash { color: var(--desk-dim); }
h1 { font-size: clamp(2.1rem, 5vw, 4.15rem); margin: 14px 0 12px; }
.mast-copy > p:not(.mast-kicker) { color: var(--desk-dim); max-width: 31em; }
.mast-action { margin-top: 22px; display: inline-flex; min-height: 44px; align-items: center; gap: 14px; padding: 5px 13px; color: var(--desk-signal); border: 1px solid var(--desk-line); border-radius: var(--r-sm); font-weight: 650; }
.mast-action:hover { background: var(--desk-soft); }
.mast-figure { width: min(100%, 265px); justify-self: end; }
.mast-figure figcaption { display: flex; justify-content: end; gap: 8px; margin: -4px 6% 0; color: var(--desk-dim); font-size: var(--fs-10); letter-spacing: .11em; }
.mast-figure figcaption span { color: var(--desk-orange); }
.overview { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) minmax(0, 1.25fr); border-block: 1px solid var(--line); }
.overview > div { display: grid; gap: 5px; align-content: start; min-width: 0; padding: 12px clamp(8px, 2vw, 23px); }
.overview > div + div { border-left: 1px solid var(--line); }
.overview dt { color: var(--ink-3); font-size: var(--fs-12); }
.overview dd { font-size: clamp(1.3rem, 2.7vw, 2rem); line-height: 1.15; font-weight: 600; overflow-wrap: anywhere; }
.overview .at { font-size: clamp(.76rem, 1.7vw, 1.22rem); margin-top: 3px; }
.ledger-head { display: flex; justify-content: space-between; align-items: end; flex-wrap: wrap; gap: 12px 20px; margin-bottom: 12px; }
.ledger-head h2 { margin-top: 3px; }
.result-count { color: var(--edition); font-size: var(--fs-13); margin-left: 5px; }
.searchbar { display: flex; align-items: stretch; gap: 8px; min-width: 0; }
.searchbar :deep(.inp) { min-width: 0; width: min(35vw, 270px); background: var(--surface); }
.directory-skeleton { display: grid; gap: 9px; width: 100%; }
.dir-skeleton-row { display: grid; grid-template-columns: minmax(0, 1.2fr) minmax(0, 1fr) minmax(0, .6fr); gap: 16px; padding: 14px 16px; border: 1px solid var(--line); border-radius: var(--r-md); background: var(--surface); }
.sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; border: 0; }
.notice + .ledger, .notice + .waiting, .notice + .notice { margin-top: 12px; }
.waiting { display: flex; align-items: center; gap: 10px; border-top: 1px solid var(--line); padding: 23px 0; color: var(--ink-3); }
.ledger { background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-lg); }
.columns, .number-line { display: grid; grid-template-columns: minmax(205px, 1.43fr) minmax(135px, 1fr) minmax(70px, .55fr) auto; align-items: center; gap: clamp(8px, 2vw, 22px); padding-inline: clamp(13px, 2vw, 23px); }
.columns { min-height: 42px; color: var(--ink-3); font-size: var(--fs-12); background: var(--muted-surface); border-radius: 11px 11px 0 0; }
.columns span:last-child { min-width: 177px; }
.number-line { border-top: 1px solid var(--line); padding-block: 15px; }
.identity { display: flex; gap: 11px; align-items: center; min-width: 0; }
.country { flex: none; width: 43px; min-height: 44px; padding: 5px 2px; display: grid; align-content: center; justify-items: center; gap: 2px; background: var(--acc-soft); border-radius: var(--r-sm); color: var(--acc); font-size: var(--fs-10); }
.identity-copy { min-width: 0; }
.phone { display: inline-flex; align-items: center; min-height: 40px; color: var(--ink-1); font-size: clamp(.95rem, 1.7vw, 1.22rem); font-weight: 700; line-height: 1.25; overflow-wrap: anywhere; }
.phone:hover { color: var(--acc); text-decoration: underline; text-underline-offset: .2em; }
.identity-copy p, time, .record-note { color: var(--ink-3); font-size: var(--fs-12); overflow-wrap: anywhere; }
.expiry, .message-cell { display: grid; gap: 3px; align-content: center; min-width: 0; }
.line-actions { display: flex; align-items: center; gap: 4px; justify-content: end; }
.line-actions .btn { white-space: nowrap; }
.read-link { color: var(--acc); display: inline-flex; align-items: center; min-height: 40px; }
.mobile-field { display: none; }
.my-lines { display: grid; gap: 12px; }
.my-head { margin-bottom: 0; }
.my-note { color: var(--ink-3); font-size: var(--fs-12); margin-top: 4px; }
.my-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 258px), 1fr)); gap: 12px; }
.my-card {
  display: grid; gap: 9px; padding: 15px; min-width: 0;
  border: 1px solid var(--acc-line); border-radius: var(--r-lg); background: var(--acc-soft-2);
}
.my-card header, .my-card footer { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 6px 10px; }
.my-card h3 { font-size: clamp(1.06rem, 2vw, 1.3rem); letter-spacing: -.03em; overflow-wrap: anywhere; }
.my-label { font-size: var(--fs-12); overflow-wrap: anywhere; }
.my-expiry { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 6px 10px; padding-block: 8px; border-block: 1px solid var(--acc-line); font-size: var(--fs-12); }
@media (max-width: 800px) {
  .columns { display: none; }
  .number-line { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px 10px; }
  .number-line:first-child { border-top: 0; }
  .identity, .line-actions { grid-column: 1 / -1; }
  .line-actions { justify-content: space-between; border-top: 1px solid var(--line); padding-top: 8px; }
  .mobile-field { display: inline-block; color: var(--ink-3); font-size: var(--fs-11); }
  .identity .phone { min-height: 40px; display: inline-flex; align-items: center; }
}
@media (max-width: 560px) {
  .masthead { grid-template-columns: minmax(0, 1fr); min-height: 0; gap: 6px; }
  .mast-figure { display: none; }
  .mast-action { margin-top: 15px; }
  .searchbar { width: 100%; }
  .searchbar :deep(.inp) { flex: 1 1 0; width: auto; }
}
</style>

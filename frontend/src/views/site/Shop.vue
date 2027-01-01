<template>
  <div class="sd-page">
    <header class="exchange-head" aria-labelledby="shop-title">
      <div>
        <p class="eyebrow exchange-index"><span aria-hidden="true" /> SIGNAL DESK / EXCHANGE</p>
        <h1 id="shop-title" class="display-type">号码兑换</h1>
        <p>选择一个号码，使用兑换码将它加入「我的工作台」。无需在线付款；使用期按兑换码时长从兑换时开始计算，与运营商的号码服务期分开。</p>
      </div>
      <RouterLink :to="{ name: auth.username ? 'siteMe' : 'siteLogin', query: auth.username ? undefined : { next: '/shop' } }" class="btn exchange-link">
        <Icon :name="auth.username ? 'inbox' : 'lock'" :size="17" />{{ auth.username ? '我的工作台' : '登录后兑换' }}
      </RouterLink>
    </header>

    <ol class="exchange-steps" aria-label="兑换流程">
      <li><span class="step-no mono">01</span><div><strong>选号码</strong><small>按国家或地区筛选目录</small></div></li>
      <li><span class="step-no mono">02</span><div><strong>输兑换码</strong><small>使用期从兑换时开始计算</small></div></li>
      <li><span class="step-no mono">03</span><div><strong>进工作台</strong><small>完整号码与私有短信立即可见</small></div></li>
    </ol>
    <SiteSessionNotice v-if="sessionInvalid" next="/shop" @recovered="sessionInvalid = false" />
    <!-- @vue-generic {import('@/api/siteTypes').AvailableSiteNumber} -->
    <DeskList v-else label="可兑换号码" path="/site/available-numbers" :params="filters" :revision="revision"
      @loaded="receiveCatalog" @fail="handleSessionFailure">
      <template #toolbar="{ busy, reload }">
        <div class="sd-toolbar shop-toolbar">
          <div>
            <p class="eyebrow accent">AVAILABLE LINES</p>
            <h2 ref="catalogHeading" class="section-title" tabindex="-1">可兑换号码 <span class="shop-count mono">{{ total }}</span></h2>
            <p class="sd-note">完整号码仅在兑换成功后显示；使用期从兑换时开始，按兑换码时长计算。</p>
          </div>
          <div class="shop-tools">
            <div class="country-filter" role="group" aria-label="按国家或地区筛选">
              <button type="button" class="country-chip" :class="{ active: !country }" :aria-pressed="!country" @click="country = ''">全部</button>
              <button v-for="value in countries" :key="value" type="button" class="country-chip" :class="{ active: country === value }" :aria-pressed="country === value" @click="country = value">{{ countryLabel(value) }}</button>
            </div>
            <AppButton variant="outline" size="sm" :loading="busy" @click="reload">
              <template #icon><Icon name="refresh" :size="15" /></template>刷新目录
            </AppButton>
          </div>
        </div>
      </template>
      <template #default="{ items }">
        <div class="shop-grid">
          <article v-for="(line, index) in items" :key="line.id" class="shop-card">
            <header class="shop-card-head">
              <span class="country-badge"><span class="signal-bars" aria-hidden="true"><i /><i /><i /><i /></span>{{ line.country_code ? countryLabel(line.country_code) : '—' }}</span>
              <span class="shop-index mono">{{ String(index + 1).padStart(2, '0') }}</span>
            </header>
            <h3 class="shop-phone mono">{{ formatPhone(line.phone_masked) || '—' }}</h3>
            <div class="shop-meta">
              <span class="shop-chip">{{ line.package_id || '标准套餐' }}</span>
              <span class="shop-chip accent">按月计费</span>
            </div>
            <dl class="shop-facts">
              <div><dt>号码状态</dt><dd><span class="avail-dot" aria-hidden="true" />可用 · 已脱敏</dd></div>
              <div><dt>使用期</dt><dd>兑换后开始</dd></div>
            </dl>
            <footer class="shop-card-foot">
              <AppButton variant="primary" size="sm" aria-haspopup="dialog" :aria-label="`兑换号码 ${formatPhone(line.phone_masked)}`" @click="choose(line)">
                <template #icon><Icon name="ticket" :size="15" /></template>{{ auth.username ? '兑换号码' : '登录后兑换' }}
              </AppButton>
            </footer>
          </article>
        </div>
      </template>
      <template #empty>
        <EmptyState :icon="country ? 'search' : 'phone'" :title="country ? '该地区暂无可兑换号码' : '暂无可兑换号码'"
          :hint="country ? '换一个地区，或查看全部可兑换号码。' : '管理员备好可兑换号码后，它们会出现在这里。'">
          <template v-if="country" #action><AppButton variant="outline" size="sm" @click="clearCountry">查看全部</AppButton></template>
        </EmptyState>
      </template>
    </DeskList>

    <AppModal :model-value="!!selected" :title="result ? '兑换已完成' : '确认兑换号码'" :close-on-backdrop="false"
      @update:model-value="closeDialog">
      <div v-if="result" class="sd-stack sd-dialog-copy">
        <p ref="resultNotice" class="notice ok" role="status" tabindex="-1"><Icon name="checkCircle" :size="17" />
          {{ result.already_redeemed ? '这笔兑换已完成，未重复扣减兑换次数。' : '号码已加入「我的工作台」。' }}
        </p>
        <p class="mono redeemed-phone">{{ formatPhone(result.phone_display) }}</p>
        <dl class="exchange-facts">
          <div><dt>兑换单号</dt><dd class="mono">{{ result.order_no }}</dd></div>
          <div><dt>使用期至（本机时间）</dt><dd class="mono">{{ result.expire_at ? dateTime(result.expire_at, 'upstream') : '长期' }}</dd></div>
        </dl>
      </div>
      <form v-else-if="selected" id="site-redeem" class="sd-stack sd-dialog-copy" @submit.prevent="redeem">
        <dl class="exchange-facts">
          <div><dt>待兑换号码</dt><dd class="mono">{{ formatPhone(selected.phone_masked) }}</dd></div>
          <div><dt>使用期</dt><dd>从兑换时开始，按兑换码时长计算</dd></div>
        </dl>
        <div class="field">
          <label class="field-label" for="site-redeem-code">兑换码</label>
          <AppInput v-model="code" input-id="site-redeem-code" icon="ticket" mono described-by="site-redeem-note"
            :maxlength="64" :disabled="redeeming" required />
          <p id="site-redeem-note" class="field-hint">成功兑换将使用此码的 1 次兑换机会；兑换后使用期从当前时间起算。请勿分享未使用的码。</p>
        </div>
        <p v-if="redeemError" class="notice bad" role="alert"><Icon name="alert" :size="17" />{{ redeemError }}</p>
      </form>
      <template #footer>
        <AppButton variant="ghost" :disabled="redeeming" @click="closeDialog(false)">{{ result ? '关闭' : '取消' }}</AppButton>
        <RouterLink v-if="result" :to="{ name: 'siteMe' }" class="btn btn-primary">查看我的号码<Icon name="arrowRight" :size="16" /></RouterLink>
        <AppButton v-else type="submit" form="site-redeem" variant="primary" :loading="redeeming">{{ redeeming ? '正在兑换…' : '确认兑换' }}</AppButton>
      </template>
    </AppModal>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import AppModal from '@/components/AppModal.vue'
import EmptyState from '@/components/EmptyState.vue'
import Icon from '@/components/Icon.vue'
import DeskList from '@/components/siteDesk/DeskList.vue'
import SiteSessionNotice from '@/components/siteDesk/SiteSessionNotice.vue'
import { ApiError, apiPost } from '@/api/client'
import type { AvailableSiteNumber, AvailableSiteNumbers, SiteRedeemResult } from '@/api/siteTypes'
import { useSiteAuthStore } from '@/stores/siteAuth'
import { countryLabel } from '@/utils/candidates'
import { formatPhone } from '@/utils/format'
import { dateTime } from '@/utils/time'

const auth = useSiteAuthStore()
const router = useRouter()
const country = ref('')
const countries = ref<string[]>([])
const total = ref(0)
const filters = computed(() => ({ country: country.value || undefined }))
const revision = ref(0)
const catalogHeading = ref<HTMLElement | null>(null)
const sessionInvalid = ref(false)
const selected = ref<AvailableSiteNumber | null>(null)
const code = ref('')
const redeeming = ref(false)
const result = ref<SiteRedeemResult | null>(null)
const resultNotice = ref<HTMLElement | null>(null)
const redeemError = ref('')
let live = true

function receiveCatalog(data: Pick<AvailableSiteNumbers, 'countries' | 'total'> | { countries?: string[]; total?: number }) {
  countries.value = [...new Set([...(data.countries ?? []), country.value].filter(Boolean))].sort()
  total.value = data.total ?? 0
}
function clearCountry() {
  country.value = ''
  catalogHeading.value?.focus()
}
function resetDialog() {
  selected.value = null
  code.value = ''
  result.value = null
  redeemError.value = ''
}
function handleSessionFailure(error: unknown): boolean {
  if (!(error instanceof ApiError) || error.status !== 401) return false
  sessionInvalid.value = true
  resetDialog()
  return true
}
function choose(line: AvailableSiteNumber) {
  if (redeeming.value || sessionInvalid.value) return
  if (!auth.username) {
    void router.push({ name: 'siteLogin', query: { next: '/shop' } })
    return
  }
  if (auth.needsPassword) {
    void router.push({ name: 'siteSetPassword', query: { next: '/shop' } })
    return
  }
  resetDialog()
  selected.value = line
}
async function closeDialog(open: boolean) {
  if (open || redeeming.value) return
  const completed = !!result.value
  resetDialog()
  if (completed) {
    await nextTick()
    catalogHeading.value?.focus({ preventScroll: true })
  }
}
async function redeem() {
  if (!selected.value || redeeming.value || sessionInvalid.value) return
  const submittedCode = code.value.trim()
  if (!submittedCode) { redeemError.value = '请输入兑换码。'; return }
  redeeming.value = true
  redeemError.value = ''
  try {
    const data = await apiPost<SiteRedeemResult>('/site/redeem', { code: submittedCode, number_id: selected.value.id })
    if (!live || sessionInvalid.value) return
    result.value = data
    code.value = ''
    revision.value++
    await nextTick()
    resultNotice.value?.focus()
  } catch (err) {
    if (!live) return
    if (err instanceof ApiError && err.status === 401) {
      void router.push({ name: 'siteLogin', query: { next: '/shop' } })
      return
    }
    if (handleSessionFailure(err)) return
    // Use the controlled site error, never echo the code from input or internal failures.
    redeemError.value = err instanceof ApiError && err.status >= 400 && err.status < 500
      ? err.message.split(submittedCode).join('••••')
      : '暂时无法确认兑换结果，请用同一码和号码重试，或在兑换记录中查看。'
  } finally { redeeming.value = false }
}
watch(() => auth.username, (username, previous) => {
  if (previous && username !== previous) {
    sessionInvalid.value = true
    resetDialog()
  }
})
onMounted(() => { void auth.me(false) })
onBeforeUnmount(() => { live = false; resetDialog() })
</script>

<style scoped>
.exchange-head {
  display: flex; align-items: end; justify-content: space-between; flex-wrap: wrap; gap: 15px 24px;
  padding: clamp(18px, 3.7vw, 40px); border-radius: var(--r-lg); background: var(--desk); color: var(--desk-ink);
  --focus-color: var(--desk-signal);
}
.exchange-index { display: flex; align-items: center; gap: 8px; color: var(--desk-signal); }
.exchange-index > span { width: 7px; height: 7px; background: var(--desk-orange); }
.exchange-head h1 { margin: 7px 0 9px; font-size: clamp(2.1rem, 5vw, 3.9rem); }
.exchange-head p:last-child { max-width: 48ch; color: var(--desk-dim); }
.exchange-link { color: var(--desk-signal); border-color: var(--desk-line); }
.exchange-link:hover { background: var(--desk-soft); }
.shop-toolbar { align-items: start; }
.shop-count { margin-left: 4px; color: var(--edition); font-size: var(--fs-13); font-weight: 600; }
.shop-tools { display: flex; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: 7px; }
.country-filter { display: flex; flex-wrap: wrap; gap: 4px; }
.country-chip {
  min-height: 40px; padding: 4px 12px; border: 1px solid var(--line); border-radius: var(--r-xs);
  color: var(--ink-2); background: var(--surface); font-size: var(--fs-12); font-weight: 650; line-height: 1.2;
  letter-spacing: .04em; cursor: pointer;
}
.country-chip:hover { border-color: var(--acc); color: var(--acc); }
.country-chip.active { border-color: var(--acc); color: var(--acc); background: var(--acc-soft); }
.exchange-steps { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }
.exchange-steps li {
  display: flex; align-items: center; gap: 11px; min-width: 0; padding: 12px 14px;
  border: 1px solid var(--line); border-radius: var(--r-lg); background: var(--surface); box-shadow: var(--sh-1);
}
.exchange-steps li > div { display: grid; gap: 1px; min-width: 0; }
.exchange-steps strong { font-size: var(--fs-13); }
.exchange-steps small { color: var(--ink-3); font-size: var(--fs-11); line-height: 1.35; overflow-wrap: anywhere; }
.step-no {
  display: grid; place-items: center; width: 38px; height: 38px; flex: none; border-radius: 12px;
  color: var(--acc); background: var(--acc-soft); border: 1px solid var(--acc-line); font-size: var(--fs-12); font-weight: 750;
}
.signal-bars { display: inline-flex; align-items: end; gap: 1.5px; height: 11px; }
.signal-bars i { width: 3px; border-radius: 1px; background: currentColor; }
.signal-bars i:nth-child(1) { height: 4px; opacity: .45; }
.signal-bars i:nth-child(2) { height: 6px; opacity: .65; }
.signal-bars i:nth-child(3) { height: 8px; opacity: .85; }
.signal-bars i:nth-child(4) { height: 11px; }
.avail-dot { display: inline-block; width: 7px; height: 7px; margin-right: 6px; border-radius: 50%; background: var(--ok); box-shadow: 0 0 0 3px var(--ok-soft); }
.shop-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 268px), 1fr)); gap: 13px; }
.shop-card {
  position: relative; display: grid; gap: 8px; min-width: 0; padding: 16px; content-visibility: auto; contain-intrinsic-size: auto 190px;
  border: 1px solid var(--line); border-radius: var(--r-lg); background: var(--surface);
  box-shadow: 0 1px 0 var(--line); transition: border-color var(--t), box-shadow var(--t), transform var(--t);
}
.shop-card::before {
  content: ''; position: absolute; inset: 0 0 auto; height: 3px; border-radius: var(--r-lg) var(--r-lg) 0 0;
  background: linear-gradient(90deg, var(--acc), var(--desk-signal)); opacity: .85;
}
@media (hover: hover) { .shop-card:hover { border-color: var(--acc); box-shadow: var(--sh-2); transform: translateY(-2px); } }
@media (max-width: 640px) { .exchange-steps { grid-template-columns: minmax(0, 1fr); } .exchange-steps li { padding-block: 10px; } }
.shop-index { color: var(--ink-3); font-size: var(--fs-11); letter-spacing: .08em; }
.shop-meta { display: flex; flex-wrap: wrap; gap: 5px; }
.shop-chip {
  padding: 2px 8px; border: 1px solid var(--line); border-radius: 999px;
  color: var(--ink-2); font-size: var(--fs-11); font-weight: 600;
}
.shop-chip.accent { border-color: var(--acc-line); color: var(--acc); background: var(--acc-soft); }
.shop-card-head, .shop-card-foot { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 6px 10px; }
.country-badge { display: inline-flex; align-items: center; gap: 4px; padding: 2px 7px; border-radius: var(--r-xs); color: var(--acc); background: var(--acc-soft); font-size: var(--fs-11); font-weight: 650; }
.shop-phone { font-size: clamp(1.12rem, 2.2vw, 1.4rem); line-height: 1.25; letter-spacing: -.035em; overflow-wrap: anywhere; }
.shop-facts { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 8px 12px; margin: 0; padding-block: 9px; border-block: 1px solid var(--line); }
.shop-facts > div { display: grid; gap: 3px; min-width: 0; }
.shop-facts dt { color: var(--ink-3); font-size: var(--fs-11); }
.shop-facts dd { margin: 0; font-size: var(--fs-12); overflow-wrap: anywhere; }
.shop-card-foot { margin-top: 1px; justify-content: flex-end; }
.shop-card-foot .btn { width: 100%; justify-content: center; }
.exchange-facts { display: grid; gap: 6px; padding-block: var(--sp-2); border-block: 1px solid var(--line); }
.exchange-facts > div { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 4px 12px; }
.exchange-facts dt { color: var(--ink-3); }
.exchange-facts dd { font-weight: var(--fw-semibold); }
.redeemed-phone { font-size: var(--fs-21); font-weight: var(--fw-bold); }
@media (max-width: 700px) {
  .shop-toolbar, .shop-tools { width: 100%; }
  .shop-tools { justify-content: space-between; align-items: flex-start; }
  .country-filter { flex: 1 1 auto; }
}
@media (max-width: 520px) { .shop-tools { width: 100%; justify-content: space-between; } .shop-card { padding: 13px; } }
</style>

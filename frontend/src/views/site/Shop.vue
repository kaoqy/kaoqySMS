<template>
  <div class="sd-page">
    <header class="exchange-head" aria-labelledby="shop-title">
      <div>
        <p class="eyebrow exchange-index"><span aria-hidden="true" /> SIGNAL DESK / EXCHANGE</p>
        <h1 id="shop-title" class="display-type">号码兑换</h1>
        <p>选择一个号码，使用兑换码将它加入你的私人工作台。无需在线付款，兑换不会延长现有有效期。</p>
      </div>
      <RouterLink :to="{ name: 'siteMe' }" class="btn exchange-link"><Icon name="inbox" :size="17" />我的工作台</RouterLink>
    </header>

    <SiteSessionNotice v-if="sessionInvalid" next="/shop" @recovered="sessionInvalid = false" />
    <!-- @vue-generic {import('@/api/siteTypes').AvailableSiteNumber} -->
    <DeskList v-else label="可兑换号码" path="/site/available-numbers" :params="filters" :revision="revision"
      @loaded="receiveCatalog" @fail="handleSessionFailure">
      <template #toolbar="{ busy, reload }">
        <div class="sd-toolbar">
          <div>
            <p class="eyebrow accent">AVAILABLE LINES</p>
            <h2 ref="catalogHeading" class="section-title" tabindex="-1">可兑换号码</h2>
            <p class="sd-note">完整号码仅在兑换成功后显示。到期时间按本机时区显示。</p>
          </div>
          <div class="sd-actions shop-tools">
            <div class="field">
              <label for="shop-country" class="sr-only">按国家或地区筛选</label>
              <select id="shop-country" v-model="country" class="sd-input" :disabled="!country && !countries.length">
                <option value="">全部国家 / 地区</option>
                <option v-for="value in countries" :key="value" :value="value">{{ value }}</option>
              </select>
            </div>
            <AppButton variant="outline" size="sm" :loading="busy" @click="reload">
              <template #icon><Icon name="refresh" :size="15" /></template>刷新目录
            </AppButton>
          </div>
        </div>
      </template>
      <template #default="{ items }">
        <div class="card sd-ledger shop-ledger">
          <div class="sd-ledger-head" aria-hidden="true"><span>号码 / 地区</span><span>套餐</span><span>号码到期</span><span>操作</span></div>
          <ul role="list">
            <li v-for="line in items" :key="line.id" class="sd-ledger-row">
              <div class="sd-cell sd-primary-cell">
                <div class="sd-identity">
                  <span class="sd-signal mono"><Icon name="signal" :size="15" />{{ line.country_code || '—' }}</span>
                  <div>
                    <strong class="sd-name mono">{{ formatPhone(line.phone_masked) || '—' }}</strong>
                    <p class="sd-note">号码已脱敏</p>
                  </div>
                </div>
              </div>
              <div class="sd-cell"><span class="sd-cell-label">套餐</span><span class="mono">{{ line.package_id || '—' }}</span></div>
              <div class="sd-cell">
                <span class="sd-cell-label">号码到期</span>
                <time v-if="line.expire_at" class="mono" :datetime="line.expire_at">{{ dateTime(line.expire_at, 'upstream') }}</time>
                <span v-else class="faint">未知</span>
              </div>
              <div class="sd-cell sd-actions">
                <AppButton variant="outline" size="sm" aria-haspopup="dialog" :aria-label="`兑换号码 ${formatPhone(line.phone_masked)}`" @click="choose(line)">
                  <template #icon><Icon name="ticket" :size="15" /></template>兑换号码
                </AppButton>
              </div>
            </li>
          </ul>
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
          {{ result.already_redeemed ? '这笔兑换已完成，未重复扣减兑换次数。' : '号码已加入你的私人工作台。' }}
        </p>
        <p class="mono redeemed-phone">{{ formatPhone(result.phone_display) }}</p>
        <dl class="exchange-facts">
          <div><dt>兑换单号</dt><dd class="mono">{{ result.order_no }}</dd></div>
          <div><dt>号码到期（本机时间）</dt><dd class="mono">{{ dateTime(result.expire_at, 'upstream') }}</dd></div>
        </dl>
      </div>
      <form v-else-if="selected" id="site-redeem" class="sd-stack sd-dialog-copy" @submit.prevent="redeem">
        <dl class="exchange-facts">
          <div><dt>待兑换号码</dt><dd class="mono">{{ formatPhone(selected.phone_masked) }}</dd></div>
          <div><dt>号码到期（本机时间）</dt><dd class="mono">{{ dateTime(selected.expire_at, 'upstream') }}</dd></div>
        </dl>
        <div class="field">
          <label class="field-label" for="site-redeem-code">兑换码</label>
          <AppInput v-model="code" input-id="site-redeem-code" icon="ticket" mono described-by="site-redeem-note"
            :maxlength="64" :disabled="redeeming" required />
          <p id="site-redeem-note" class="field-hint">成功兑换将使用此码的 1 次兑换机会。请勿分享未使用的码。</p>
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
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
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
import { formatPhone } from '@/utils/format'
import { dateTime } from '@/utils/time'

const auth = useSiteAuthStore()
const country = ref('')
const countries = ref<string[]>([])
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

function receiveCatalog(data: Pick<AvailableSiteNumbers, 'countries'> | { countries?: string[] }) {
  countries.value = [...new Set([...(data.countries ?? []), country.value].filter(Boolean))].sort()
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
    if (!live || handleSessionFailure(err)) return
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
.shop-tools { justify-content: flex-end; }
.shop-tools .field { flex: 1 1 130px; }
.shop-ledger { --sd-columns: minmax(0, 1.4fr) minmax(0, .85fr) minmax(0, .95fr) minmax(115px, .62fr); }
.shop-ledger .sd-ledger-head span:last-child { text-align: end; }
.exchange-facts { display: grid; gap: 6px; padding-block: var(--sp-2); border-block: 1px solid var(--line); }
.exchange-facts > div { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 4px 12px; }
.exchange-facts dt { color: var(--ink-3); }
.exchange-facts dd { font-weight: var(--fw-semibold); }
.redeemed-phone { font-size: var(--fs-21); font-weight: var(--fw-bold); }
@media (max-width: 520px) { .shop-tools { width: 100%; justify-content: space-between; } }
</style>

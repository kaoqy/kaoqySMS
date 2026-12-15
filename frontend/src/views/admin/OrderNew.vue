<template>
  <div class="purchase">
    <nav aria-label="下单步骤" class="purchase-progress">
      <ol role="list">
        <li v-for="(step, i) in stages" :key="step" :aria-current="activeStep === i + 1 ? 'step' : undefined">
          <span class="mono step-index" aria-hidden="true">0{{ i + 1 }}</span>{{ step }}
        </li>
      </ol>
    </nav>

    <div v-if="order" class="payment-sheet" ref="paymentPanel">
      <h2 class="section-title payment-heading" tabindex="-1">{{ order.status === 'paid' ? '支付已确认' : '订单与付款' }}</h2>
      <template v-if="order.status === 'paid'">
        <p class="notice ok" role="status"><Icon name="checkCircle" :size="17" /> {{ checkResult || '支付已确认。' }}</p>
        <p class="faint">订单号 <span class="mono">{{ order.order_no }}</span></p>
      </template>
      <template v-else>
        <PaymentTicket :order="order" />
        <p v-if="checkResult" class="notice" :class="checkTone" :role="checkTone === 'bad' ? 'alert' : 'status'">{{ checkResult }}</p>
        <p v-else class="faint pay-note">付款后回到这里，点击「已完成支付」确认结果。</p>
      </template>
      <div class="footer-actions">
        <AppButton variant="ghost" :disabled="checking" @click="resetOrder">
          <template #icon><Icon name="arrowLeft" :size="15" /></template>
          重新选号
        </AppButton>
        <RouterLink v-if="order.status === 'paid'" to="/admin/numbers" class="btn btn-primary">去「我的号码」查看</RouterLink>
        <AppButton v-else variant="outline" :loading="checking" @click="check">
          <template #icon><Icon name="checkCircle" :size="15" /></template>
          已完成支付
        </AppButton>
        <RouterLink v-if="order.status !== 'paid'" to="/admin/orders" class="btn btn-ghost">去订单清单</RouterLink>
      </div>
    </div>

    <div v-else class="purchase-columns">
      <div class="purchase-form" ref="selectionPanel">
        <section class="step" aria-labelledby="purchase-source-title">
          <header class="step-head">
            <p class="eyebrow">01 / SOURCE</p>
            <h2 id="purchase-source-title" class="section-title" tabindex="-1">选择账号与国家</h2>
            <p class="faint">只有正常状态且未持有号码的账号可以选号；已占号账号自动过滤。</p>
          </header>
          <DeskState v-if="accountsError" kind="error" title="无法读取账号池" :hint="accountsError">
            <template #action><AppButton size="sm" variant="outline" @click="loadAccounts">重试</AppButton></template>
          </DeskState>
          <DeskState v-else-if="loadingAccounts" kind="loading" icon="clock" title="正在读取账号池…" />
          <DeskState v-else-if="!accounts.length" icon="users" title="没有可下单的空账号" hint="持有号码的账号已自动过滤；可先在账号池添加账号，或释放账号下的号码后再来选号。">
            <template #action><RouterLink to="/admin/accounts" class="btn btn-outline btn-sm">去账号池</RouterLink></template>
          </DeskState>
          <form v-else class="source-form" @submit.prevent="loadNumbers">
            <div class="source-field account-field">
              <span class="field-name">下单账号</span>
              <select class="account-select" :value="accountId ?? ''" :disabled="loadingNumbers || ordering || !activeAccountCount" aria-label="下单账号" @change="pickAccount">
                <option v-if="accountId === null" value="" disabled>没有可用账号</option>
                <option v-for="a in accounts" :key="a.id" :value="a.id" :disabled="a.status !== 'active'">
                  #{{ a.id }} {{ a.email }} · {{ statusMeta(a.status).label }}<template v-if="a.balance != null"> · 余额 {{ a.balance }}</template>
                </option>
              </select>
            </div>
            <div class="source-field country-field">
              <span class="field-name">国家代码</span>
              <AppInput v-model="country" mono placeholder="CA" aria-label="国家代码" :disabled="loadingNumbers || ordering" />
            </div>
            <AppButton type="submit" variant="primary" :loading="loadingNumbers" :disabled="accountId === null || ordering" class="fetch-action">
              <template #icon><Icon name="refresh" :size="15" /></template>
              {{ matchingBatch && candidates.length ? '换一批号码' : '拉取号码' }}
            </AppButton>
            <p v-if="!activeAccountCount" class="faint long-field">当前没有正常账号。<RouterLink to="/admin/accounts" class="text-link">去账号池查看</RouterLink></p>
          </form>
        </section>

        <section class="step" aria-labelledby="purchase-selection-title" :aria-busy="loadingNumbers">
          <header class="step-head step-head-with-meta">
            <div>
              <p class="eyebrow">02 / SELECTION</p>
              <h2 id="purchase-selection-title" class="section-title">选择号码与套餐</h2>
              <p class="faint">已购套餐不可重复购买。</p>
            </div>
            <p v-if="matchingBatch && fetchedAt" class="faint batch-time mono">本批 {{ shortTime(fetchedAt) }}</p>
          </header>

          <DeskState v-if="numbersError" kind="error" title="号码拉取失败" :hint="numbersError">
            <template #action><AppButton size="sm" variant="outline" :disabled="accountId === null || ordering" @click="loadNumbers">重试</AppButton></template>
          </DeskState>
          <DeskState v-else-if="loadingNumbers" kind="loading" icon="clock" title="正在拉取可购买号码…" />
          <DeskState v-else-if="!matchingBatch" icon="phone" title="尚未拉取当前号码批次" hint="确认账号与国家后，点击「拉取号码」。" />
          <DeskState v-else-if="!candidates.length" icon="search" title="当前没有可选号码" hint="可以重新拉取，或更换国家代码后再试。" />

          <div v-else class="candidate-pick">
            <div class="candidate-toolbar">
              <div class="candidate-title">
                <span class="field-name">可选号码</span>
                <p class="faint">{{ candidates.length }} 个号码<template v-if="candidateQuery.trim()"> · 匹配 {{ filteredCandidates.length }} 个</template></p>
              </div>
              <AppInput v-model="candidateQuery" type="search" icon="search" size="sm" placeholder="筛选号码" aria-label="筛选号码" />
            </div>
            <fieldset class="candidate-board" :disabled="ordering">
              <legend class="sr-only">选择号码</legend>
              <p v-if="!filteredCandidates.length" class="candidate-empty faint">没有匹配的号码，清除筛选后再试。</p>
              <label v-for="c in filteredCandidates" :key="c.phone_number" class="candidate-row"
                :class="{ selected: c.phone_number === selected, unavailable: !hasPackage(c) }">
                <input v-model="selected" type="radio" name="purchase-number" :value="c.phone_number"
                  :disabled="ordering || !hasPackage(c)" @change="setDefaultPackage" />
                <span class="candidate-main">
                  <strong class="mono">{{ formatPhone(c.phone_number, c.phone_display) }}</strong>
                  <span class="faint">{{ requestCountry }} · {{ packageSummary(c) }}</span>
                </span>
                <span class="candidate-price mono">{{ packagePrice(c.buy_price) }}</span>
                <span class="candidate-badge" :class="{ muted: !hasPackage(c) }">{{ hasPackage(c) ? '可购买' : '暂无套餐' }}</span>
              </label>
            </fieldset>
            <div v-if="selectedCandidate" class="selected-strip">
              <span class="eyebrow">SELECTED LINE</span>
              <strong class="mono">{{ formatPhone(selectedCandidate.phone_number, selectedCandidate.phone_display) }}</strong>
              <span class="faint">{{ requestCountry }} · {{ packageSummary(selectedCandidate) }}</span>
            </div>
            <fieldset v-if="selectedCandidate?.packages.length" class="packages" :disabled="ordering">
              <legend class="field-name">可用套餐</legend>
              <label v-for="p in selectedCandidate.packages" :key="p.id" class="package" :class="{ unavailable: p.already_bought }">
                <input v-model="packageId" type="radio" name="purchase-package" :value="p.id" :disabled="p.already_bought" @change="error = ''" />
                <span class="package-label">{{ p.label }}</span>
                <span v-if="p.already_bought" class="faint package-badge">已购</span>
                <span v-else-if="p.recommended" class="recommended package-badge">推荐</span>
                <strong class="mono">{{ packagePrice(p.buy_price) }}</strong>
              </label>
            </fieldset>
            <p v-if="selectedCandidate && !hasPackage(selectedCandidate)" class="faint">此号码没有可购买的套餐，请改选其他号码。</p>
          </div>
        </section>
      </div>

      <aside class="summary-sheet" aria-labelledby="purchase-summary-title">
        <p class="eyebrow">03 / REVIEW</p>
        <h2 id="purchase-summary-title" class="section-title">订单摘要</h2>
        <dl class="summary-lines">
          <div><dt>账号</dt><dd class="mono">{{ accountLabel }}</dd></div>
          <div><dt>国家</dt><dd class="mono">{{ requestCountry }}</dd></div>
          <div><dt>号码</dt><dd class="mono">{{ selectedCandidate ? formatPhone(selectedCandidate.phone_number, selectedCandidate.phone_display) : '未选择' }}</dd></div>
          <div><dt>套餐</dt><dd>{{ selectedPkg?.label ?? '未选择' }}</dd></div>
        </dl>
        <div class="summary-total">
          <span>套餐标价</span>
          <strong class="mono">{{ selectedPkg ? packagePrice(selectedPkg.buy_price) : '—' }}</strong>
        </div>
        <p v-if="error" class="notice bad" role="alert"><Icon name="alert" :size="15" /> <span>{{ error }}</span></p>
        <AppButton block variant="primary" :loading="ordering" :disabled="!canOrder" @click="submit">
          <template #icon><Icon name="wallet" :size="16" /></template>
          下单并生成支付链接
        </AppButton>
        <p class="faint pay-note">此操作只创建订单，不会自动扣款。实际支付金额以下单后的渠道金额为准。</p>
      </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { useMessage } from 'naive-ui'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import DeskState from '@/components/admin/DeskState.vue'
import Icon from '@/components/Icon.vue'
import PaymentTicket from '@/components/admin/PaymentTicket.vue'
import { apiGet, apiPost, ApiError } from '@/api/client'
import type { Account, AvailableNumbers, Candidate, OrderCheckResult, OrderCreated, Paged } from '@/api/types'
import { statusMeta } from '@/utils/labels'
import { formatAmount, formatPhone } from '@/utils/format'
import { shortTime } from '@/utils/time'

const message = useMessage()
const accounts = ref<Account[]>([])
const loadingAccounts = ref(true)
const accountsError = ref('')
const accountId = ref<number | null>(null)
const country = ref('CA')
const candidates = ref<Candidate[]>([])
const selected = ref('')
const candidateQuery = ref('')
const packageId = ref('')
const fetchedAt = ref<string | null>(null)
const fetchedCountry = ref<string | null>(null)
const loadingNumbers = ref(false)
const numbersError = ref('')
const ordering = ref(false)
const order = ref<OrderCreated | null>(null)
const checking = ref(false)
const checkResult = ref('')
const checkTone = ref<'warn' | 'bad'>('warn')
const error = ref('')
const paymentPanel = ref<HTMLElement | null>(null)
const selectionPanel = ref<HTMLElement | null>(null)

const stages = ['账号与国家', '号码与套餐', '确认与付款']
const requestCountry = computed(() => country.value.trim() || 'CA')
const matchingBatch = computed(() => fetchedCountry.value === requestCountry.value)
const activeAccountCount = computed(() => accounts.value.filter((a) => a.status === 'active').length)
const selectedCandidate = computed(() => matchingBatch.value
  ? candidates.value.find((c) => c.phone_number === selected.value)
  : undefined,
)
const filteredCandidates = computed(() => {
  const query = candidateQuery.value.trim()
  if (!query) return candidates.value
  const digits = query.replace(/\D/g, '')
  return candidates.value.filter((candidate) => formatPhone(candidate.phone_number, candidate.phone_display)
    .toLowerCase().includes(query.toLowerCase()) || (!!digits && candidate.phone_number.includes(digits)))
})
const selectedPkg = computed(() => selectedCandidate.value?.packages.find((p) => p.id === packageId.value && !p.already_bought))
const accountLabel = computed(() => {
  const a = accounts.value.find((x) => x.id === accountId.value)
  return a ? `#${a.id} ${a.email}` : '未选择'
})
const canOrder = computed(() => accountId.value !== null && !!selectedPkg.value && !loadingNumbers.value && !ordering.value && !order.value)
const activeStep = computed(() => order.value || canOrder.value || ordering.value ? 3 : matchingBatch.value ? 2 : 1)

function packagePrice(value: number) {
  return formatAmount(value, 'USD')
}

function hasPackage(candidate: Candidate) {
  return candidate.packages.some((p) => !p.already_bought)
}

function packageSummary(candidate: Candidate) {
  const count = candidate.packages.filter((p) => !p.already_bought).length
  return count ? `${count} 个可选套餐` : '暂不可购'
}

async function loadAccounts() {
  loadingAccounts.value = true
  accountsError.value = ''
  try {
    const data = await apiGet<Paged<Account>>('/admin/accounts', { page: 1, size: 100, has_numbers: false })
    // 服务端已按“未持有号码”过滤；前端再过滤一次，避免旧接口返回已占号账号。
    const free = data.items.filter((a) => !a.numbers_count)
    accounts.value = free
    if (accountId.value === null || !free.some((a) => a.id === accountId.value)) {
      accountId.value = free.find((a) => a.status === 'active')?.id ?? null
    }
  } catch (err) {
    accountsError.value = err instanceof ApiError ? err.message : '加载账号失败'
  } finally {
    loadingAccounts.value = false
  }
}

function resetBatch() {
  candidates.value = []
  selected.value = ''
  packageId.value = ''
  fetchedAt.value = null
  fetchedCountry.value = null
  numbersError.value = ''
  error.value = ''
  candidateQuery.value = ''
}

watch(requestCountry, resetBatch)

function pickAccount(event: Event) {
  const id = Number((event.target as HTMLSelectElement).value)
  if (loadingNumbers.value || ordering.value || id === accountId.value) return
  if (!accounts.value.some((a) => a.id === id && a.status === 'active')) return
  accountId.value = id
  resetBatch()
}

function setDefaultPackage() {
  const packages = selectedCandidate.value?.packages ?? []
  packageId.value = (packages.find((p) => p.recommended && !p.already_bought) ?? packages.find((p) => !p.already_bought))?.id ?? ''
  error.value = ''
}

async function loadNumbers() {
  if (accountId.value === null || loadingNumbers.value || ordering.value) return
  const id = accountId.value
  const market = requestCountry.value
  const force = matchingBatch.value && candidates.value.length > 0
  loadingNumbers.value = true
  numbersError.value = ''
  error.value = ''
  try {
    const data = await apiGet<AvailableNumbers>(`/admin/accounts/${id}/available-numbers`, {
      country: market, limit: 30, nocache: force ? 1 : undefined,
    })
    candidates.value = data.items
    candidateQuery.value = ''
    fetchedAt.value = data.fetched_at
    fetchedCountry.value = market
    selected.value = (data.items.find(hasPackage) ?? data.items[0])?.phone_number ?? ''
    setDefaultPackage()
  } catch (err) {
    // Drop the selection on failure so stale prices cannot be used to order.
    resetBatch()
    numbersError.value = err instanceof ApiError ? err.message : '请重新拉取号码。'
  } finally {
    loadingNumbers.value = false
  }
}

async function submit() {
  if (!canOrder.value || accountId.value === null || !selectedCandidate.value || !selectedPkg.value) return
  ordering.value = true
  error.value = ''
  checkResult.value = ''
  try {
    order.value = await apiPost<OrderCreated>('/admin/orders', {
      account_id: accountId.value,
      phone_number: selectedCandidate.value.phone_number,
      country: fetchedCountry.value ?? requestCountry.value,
      package_id: selectedPkg.value.id,
      pay_method_id: 2,
    })
    await nextTick()
    paymentPanel.value?.querySelector<HTMLElement>('h2')?.focus()
  } catch (err) {
    error.value = err instanceof ApiError ? `${err.message}（${err.code}）` : '下单失败'
  } finally {
    ordering.value = false
  }
}

async function check() {
  if (!order.value || order.value.status === 'paid' || checking.value) return
  checking.value = true
  checkResult.value = ''
  try {
    const data = await apiPost<OrderCheckResult>(`/admin/orders/${order.value.order_no}/check`)
    order.value = { ...order.value, status: data.status }
    if (data.status === 'paid') {
      checkResult.value = '支付成功，号码已进入「我的号码」。'
      message.success('支付成功')
      await nextTick()
      paymentPanel.value?.querySelector<HTMLElement>('h2')?.focus()
    } else if (data.status === 'pending') {
      checkTone.value = 'warn'
      checkResult.value = data.message || '渠道处理中，稍后再点一次「已完成支付」。'
    } else {
      checkTone.value = 'bad'
      checkResult.value = data.message || `当前状态：${statusMeta(data.status).label}`
    }
  } catch (err) {
    checkTone.value = 'bad'
    checkResult.value = err instanceof ApiError ? err.message : '查询支付状态失败'
  } finally {
    checking.value = false
  }
}

async function resetOrder() {
  if (checking.value) return
  if (order.value?.status === 'paid') resetBatch()
  order.value = null
  checkResult.value = ''
  error.value = ''
  selected.value = ''
  packageId.value = ''
  await nextTick()
  selectionPanel.value?.querySelector<HTMLElement>('h2')?.focus()
}

onMounted(loadAccounts)
</script>

<style scoped>
.purchase { display: grid; gap: 18px; min-width: 0; container-type: inline-size; --step-pad: clamp(14px, 2.5vw, 24px); }
.purchase-progress { border-block: 1px solid var(--line); }
.purchase-progress ol { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); }
.purchase-progress li {
  padding: 9px 8px;
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 1px 7px;
  min-width: 0;
  border-bottom: 2px solid transparent;
  color: var(--ink-2);
  font-size: var(--fs-13, 13px);
}
.purchase-progress li + li { border-inline-start: 1px solid var(--line); }
.purchase-progress li[aria-current='step'] { color: var(--acc); border-bottom-color: currentColor; font-weight: 700; }
.step-index { font-size: var(--fs-12, 12px); }
.purchase-columns { display: grid; grid-template-columns: minmax(0, 1.65fr) minmax(0, 1fr); gap: 18px; align-items: start; }
.purchase-form, .summary-sheet, .payment-sheet {
  min-width: 0;
  border: 1px solid var(--line);
  border-radius: var(--r-lg, 12px);
  background: var(--surface);
}
.step + .step { border-top: 1px solid var(--line); }
.step-head { padding: var(--step-pad) var(--step-pad) 0; }
.step-head-with-meta { display: flex; align-items: flex-end; justify-content: space-between; flex-wrap: wrap; gap: 6px 10px; }
.step-head h2, .summary-sheet h2 { margin: 3px 0 4px; }
.step-head .faint, .pay-note, .source-form .faint { font-size: var(--fs-13, 13px); }
.source-form, .candidate-pick { display: grid; align-items: end; gap: 12px; padding: var(--step-pad); }
.source-form { grid-template-columns: minmax(0, 1fr) minmax(0, 8em) auto; }
.source-field { display: grid; min-width: 0; gap: 5px; }
.field-name { font-weight: 600; font-size: var(--fs-13, 13px); }
.long-field { grid-column: 1 / -1; }
.text-link { color: var(--acc); text-decoration: underline; text-underline-offset: 3px; }
.account-select {
  width: 100%; min-width: 0; min-height: 42px; padding: 7px 8px;
  border: 1px solid var(--line-strong); border-radius: var(--r-sm, 8px);
  background: var(--surface); color: var(--ink-1); font: inherit; font-size: var(--fs-13, 13px);
}
.account-select.mono { font-family: var(--font-mono); }
.account-select:disabled { opacity: .65; }
.packages { min-inline-size: 0; border: 0; padding: 0; margin: 0; }
.packages legend { padding: 0; margin-bottom: 5px; }
.package {
  display: flex; align-items: center; flex-wrap: wrap; gap: 5px 9px;
  border-top: 1px solid var(--line); min-height: 44px; padding: 7px 4px;
  cursor: pointer; overflow-wrap: anywhere;
}
.package:last-child { border-bottom: 1px solid var(--line); }
.package:has(:checked) { background: var(--acc-soft); }
.package:hover:not(.unavailable) .package-label { color: var(--acc); }
.package.unavailable { color: var(--ink-3); cursor: not-allowed; }
.package input { margin: 0; flex: none; accent-color: var(--acc); }
.package-label { flex: 1 1 9ch; min-width: 0; }
.package-badge { font-size: var(--fs-12, 12px); }
.recommended { color: var(--acc); }
.summary-sheet, .payment-sheet { padding: var(--step-pad); }
.summary-lines { margin: 10px 0 0; }
.summary-lines > div, .summary-total { display: flex; justify-content: space-between; align-items: baseline; gap: 10px; padding: 8px 0; border-top: 1px solid var(--line); }
.summary-lines dt { color: var(--ink-3); flex: none; }
.summary-lines dd { min-width: 0; margin: 0; color: var(--ink-1); text-align: right; overflow-wrap: anywhere; }
.summary-total strong { color: var(--ink-1); font-size: var(--fs-24, 24px); overflow-wrap: anywhere; }
.summary-sheet .notice { align-items: flex-start; overflow-wrap: anywhere; margin-bottom: 10px; }
.summary-sheet .notice > svg { flex: none; margin-top: 2px; }
.summary-total { margin-bottom: 10px; }
.summary-sheet .pay-note { margin-top: 9px; }
.payment-sheet { display: grid; gap: 16px; max-width: 680px; overflow-wrap: anywhere; }
.footer-actions { display: flex; flex-wrap: wrap; gap: 8px; }
.payment-heading { scroll-margin-top: 120px; }

.candidate-toolbar { display: flex; align-items: end; justify-content: space-between; flex-wrap: wrap; gap: 8px 12px; }
.candidate-title { display: grid; gap: 3px; min-width: 0; }
.candidate-title .faint { font-size: var(--fs-12, 12px); }
.candidate-toolbar :deep(.inp) { width: min(100%, 210px); background: var(--surface); }
.candidate-board {
  display: grid; max-height: 360px; overflow: auto; margin: 0; padding: 0;
  border: 1px solid var(--line); border-radius: var(--r-sm); background: var(--surface);
  scrollbar-gutter: stable;
}
.candidate-row {
  display: grid; grid-template-columns: auto minmax(0, 1fr) auto auto;
  align-items: center; gap: 9px 12px; min-width: 0; min-height: 56px;
  padding: 9px 12px; border-top: 1px solid var(--line); cursor: pointer;
  transition: background var(--t), box-shadow var(--t);
}
.candidate-row:first-of-type { border-top: 0; }
.candidate-row:hover:not(.unavailable) { background: var(--acc-soft-2); }
.candidate-row.selected { background: var(--acc-soft); box-shadow: inset 3px 0 var(--acc); }
.candidate-row.unavailable { opacity: .58; cursor: not-allowed; }
.candidate-row input { width: 17px; height: 17px; margin: 0; accent-color: var(--acc); }
.candidate-main { display: grid; gap: 2px; min-width: 0; }
.candidate-main strong { font-size: var(--fs-15, 15px); overflow-wrap: anywhere; }
.candidate-main .faint { font-size: var(--fs-12, 12px); }
.candidate-price { font-size: var(--fs-13, 13px); font-weight: 700; white-space: nowrap; }
.candidate-badge { padding: 2px 7px; border-radius: var(--r-xs); color: var(--acc); background: var(--acc-soft); font-size: var(--fs-11, 11px); font-weight: 650; white-space: nowrap; }
.candidate-badge.muted { color: var(--ink-3); background: var(--muted-surface); }
.candidate-empty { padding: 18px 14px; }
.selected-strip {
  display: flex; flex-wrap: wrap; align-items: baseline; gap: 5px 10px;
  padding: 9px 11px; border-left: 3px solid var(--acc); background: var(--muted-surface);
  overflow-wrap: anywhere;
}
.selected-strip .eyebrow { flex: none; }
.selected-strip .faint { font-size: var(--fs-12, 12px); }
@container (max-width: 850px) {
  .source-form { grid-template-columns: minmax(0, 1fr) auto; }
  .account-field { grid-column: 1 / -1; }
  .country-field { max-width: 9em; }
}
@container (max-width: 640px) {
  .purchase-columns { grid-template-columns: minmax(0, 1fr); }
  .purchase-progress li { padding-inline: 6px; }
  .summary-sheet { position: static; }
  .candidate-row { grid-template-columns: auto minmax(0, 1fr) auto; }
  .candidate-badge { grid-column: 2 / -1; justify-self: start; }
}
@container (min-width: 641px) {
  .summary-sheet { position: sticky; top: 18px; }
}
@media (pointer: coarse) {
  .purchase :is(.btn, select) { min-height: 44px; }
}
</style>

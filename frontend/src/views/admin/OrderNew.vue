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
            <p class="faint">只有正常状态且未持有号码的账号可以选号；已占号账号自动过滤。加拿大可挑具体号码，美国与澳大利亚由系统随机分配；三国可同时拉取、同屏分组选号。</p>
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
              <select class="form-select" :value="accountId ?? ''" :disabled="loadingNumbers || ordering || !activeAccountCount" aria-label="下单账号" @change="pickAccount">
                <option v-if="accountId === null" value="" disabled>没有可用账号</option>
                <option v-for="a in accounts" :key="a.id" :value="a.id" :disabled="a.status !== 'active'">
                  #{{ a.id }} {{ a.email }} · {{ statusMeta(a.status).label }}<template v-if="a.balance != null"> · 余额 {{ a.balance }}</template>
                </option>
              </select>
            </div>
            <fieldset class="source-field country-field" :disabled="loadingNumbers || ordering">
              <legend class="field-name">国家（可多选）</legend>
              <div class="country-toggle" role="group" aria-label="选择国家" aria-describedby="country-toggle-hint">
                <label v-for="c in COUNTRIES" :key="c.code" class="country-chip"
                  :class="{ active: selectedCountries.includes(c.code) }">
                  <input type="checkbox" :checked="selectedCountries.includes(c.code)"
                    :disabled="loadingNumbers || ordering || (selectedCountries.length === 1 && selectedCountries.includes(c.code))"
                    :aria-label="`${c.name} ${c.code}`" @change="toggleSelectedCountry(c.code)" />
                  <span>{{ c.name }}</span><span class="mono country-code">{{ c.code }}</span><span v-if="c.assignment === 'random'" class="country-mode">随机</span>
                </label>
              </div>
              <p id="country-toggle-hint" class="faint country-hint">至少选一个；三国同屏分组展示。加拿大挑具体号码，美国、澳大利亚随机分配、不可挑选。</p>
            </fieldset>
            <AppButton type="submit" variant="primary" :loading="loadingNumbers" :disabled="accountId === null || ordering" class="fetch-action">
              <template #icon><Icon name="refresh" :size="15" /></template>
              {{ fetchLabel }}
            </AppButton>
            <p v-if="!activeAccountCount" class="faint long-field">当前没有正常账号。<RouterLink to="/admin/accounts" class="text-link">去账号池查看</RouterLink></p>
          </form>
        </section>

        <section class="step" aria-labelledby="purchase-selection-title" :aria-busy="loadingNumbers">
          <header class="step-head step-head-with-meta">
            <div>
              <p class="eyebrow">02 / SELECTION</p>
              <h2 id="purchase-selection-title" class="section-title">选择号码与套餐</h2>
              <p class="faint">已购套餐不可重复购买；美国与澳大利亚随机分配号码，不可挑选具体号码。</p>
            </div>
            <p v-if="matchingBatch && fetchedAt" class="faint batch-time mono">本批 {{ shortTime(fetchedAt) }}</p>
          </header>

          <DeskState v-if="numbersError" kind="error" title="号码拉取失败" :hint="numbersError">
            <template #action><AppButton size="sm" variant="outline" :disabled="accountId === null || ordering" @click="loadNumbers">重试</AppButton></template>
          </DeskState>
          <DeskState v-else-if="loadingNumbers" kind="loading" icon="clock" title="正在拉取可选号码与随机选项…" />
          <DeskState v-else-if="!matchingBatch" icon="phone" title="尚未拉取当前号码批次" hint="确认账号与国家后，点击「拉取号码」。" />
          <DeskState v-else-if="!candidates.length && !countryErrors.length" icon="search" title="当前没有可选号码或随机选项" hint="可以重新拉取，或调整国家选择后再试。" />

          <div v-else class="candidate-pick">
            <div class="candidate-toolbar">
              <div class="candidate-title">
                <span class="field-name">可选号码与随机选项</span>
                <p class="faint">{{ candidates.length }} 个选项（{{ groupSummary }}）<template v-if="candidateQuery.trim()"> · 匹配 {{ filteredCount }} 个</template></p>
              </div>
              <AppInput v-model="candidateQuery" type="search" icon="search" size="sm" placeholder="筛选号码 / 国家 / 随机" aria-label="筛选号码、国家或随机分配" />
            </div>
            <p v-if="countryErrors.length" class="notice warn partial-note" role="status">
              <Icon name="alert" :size="15" />
              <span>{{ countryErrors.map((g) => `${g.label}拉取失败`).join('、') }}，其余国家可正常选购；可重新拉取重试失败国家。</span>
              <AppButton size="sm" variant="outline" :disabled="accountId === null || ordering || loadingNumbers" @click="loadNumbers">重新拉取</AppButton>
            </p>
            <fieldset class="candidate-board" :disabled="ordering">
              <legend class="sr-only">选择号码或随机分配选项（按国家分组）</legend>
              <p v-if="candidates.length && !filteredCount" class="candidate-empty faint">没有匹配的选项，清除筛选后再试。</p>
              <section v-for="group in candidateGroups" :key="group.code" class="candidate-group"
                :aria-label="`${group.label}号码`">
                <header class="candidate-group-head">
                  <span class="country-badge mono">{{ group.code }}</span>
                  <strong>{{ group.name }}</strong>
                  <span class="faint">{{ groupMeta(group) }}<template v-if="candidateQuery.trim() && !group.error"> · 匹配 {{ group.items.length }} 个</template></span>
                </header>
                <p v-if="group.error" class="candidate-group-error" role="alert">
                  <Icon name="alert" :size="14" /><span>{{ group.label }}：{{ group.error }}</span>
                </p>
                <p v-else-if="!group.items.length" class="candidate-empty faint">
                  {{ candidateQuery.trim() ? '本组没有匹配的选项。' : group.assignment === 'random' ? '本组暂无可分配的随机选项。' : '本组暂无可选号码。' }}
                </p>
                <label v-for="c in group.items" :key="candidateKey(c)" class="candidate-row"
                  :class="{ selected: candidateKey(c) === selected, unavailable: !hasPackage(c), 'random-card': isRandomCandidate(c) }">
                  <input v-model="selected" type="radio" name="purchase-number" :value="candidateKey(c)"
                    :disabled="ordering || !hasPackage(c)" :aria-label="candidateAriaLabel(c)" @change="setDefaultPackage" />
                  <span class="candidate-main">
                    <strong v-if="isRandomCandidate(c)">随机分配</strong>
                    <strong v-else class="mono">{{ formatPhone(c.phone_number, c.phone_display) }}</strong>
                    <span v-if="isRandomCandidate(c)" class="faint">号码由系统随机分配，不可挑选具体号码，支付后确认 · {{ packageSummary(c) }}</span>
                    <span v-else class="faint">{{ packageSummary(c) }}</span>
                  </span>
                  <span class="country-badge mono" :aria-label="`国家 ${countryLabel(c.country_code)}`">{{ normalizeCountryCode(c.country_code) }}</span>
                  <span class="candidate-price mono">{{ packagePrice(c.buy_price) }}</span>
                  <span class="candidate-badge" :class="{ muted: !hasPackage(c) }">{{ hasPackage(c) ? '可购买' : '暂无套餐' }}</span>
                </label>
              </section>
            </fieldset>
            <div v-if="selectedCandidate" class="selected-strip">
              <span class="eyebrow">SELECTED LINE</span>
              <strong v-if="selectedRandom">随机分配</strong>
              <strong v-else class="mono">{{ formatPhone(selectedCandidate.phone_number, selectedCandidate.phone_display) }}</strong>
              <span class="country-badge mono">{{ normalizeCountryCode(selectedCandidate.country_code) }}</span>
              <span class="faint">{{ countryLabel(selectedCandidate.country_code) }}<template v-if="selectedRandom"> · 号码由系统随机分配，不可挑选，支付后确认</template> · {{ packageSummary(selectedCandidate) }}</span>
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
            <p v-if="selectedCandidate && !hasPackage(selectedCandidate)" class="faint">此选项没有可购买的套餐，请改选其他号码或随机选项。</p>
          </div>
        </section>
      </div>

      <aside class="summary-sheet" aria-labelledby="purchase-summary-title">
        <p class="eyebrow">03 / REVIEW</p>
        <h2 id="purchase-summary-title" class="section-title">订单摘要</h2>
        <dl class="summary-lines">
          <div><dt>账号</dt><dd class="mono">{{ accountLabel }}</dd></div>
          <div><dt>国家</dt><dd>{{ summaryCountry }}</dd></div>
          <div><dt>号码</dt><dd :class="{ mono: !selectedRandom }">{{ summaryPhone }}</dd></div>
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
        <p v-if="selectedRandom" class="faint pay-note">{{ summaryCountry }}号码由系统随机分配，不可挑选具体号码，支付后确认实际号码。</p>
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
import type { Account, AvailableCountry, AvailableNumbers, Candidate, OrderCheckResult, OrderCreated, Paged } from '@/api/types'
import {
  COUNTRIES, DEFAULT_SELECTED_COUNTRIES, RANDOM_SUMMARY, candidateKey, countriesParam,
  countryLabel, groupCandidates, isRandomCandidate, normalizeCountryCode,
  orderPhoneNumber, pickDefaultCandidate, toggleCountry,
  type CandidateGroup, type CountryCode,
} from '@/utils/candidates'
import { statusMeta } from '@/utils/labels'
import { formatAmount, formatPhone } from '@/utils/format'
import { shortTime } from '@/utils/time'

const message = useMessage()
const accounts = ref<Account[]>([])
const loadingAccounts = ref(true)
const accountsError = ref('')
const accountId = ref<number | null>(null)
const selectedCountries = ref<CountryCode[]>([...DEFAULT_SELECTED_COUNTRIES])
const candidates = ref<Candidate[]>([])
const selected = ref('')
const candidateQuery = ref('')
const packageId = ref('')
const fetchedAt = ref<string | null>(null)
const fetchedCountries = ref<string | null>(null)
const fetchedAccountId = ref<number | null>(null)
const countryBatches = ref<AvailableCountry[]>([])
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
const requestCountries = computed(() => countriesParam(selectedCountries.value))
const matchingBatch = computed(() =>
  fetchedCountries.value === requestCountries.value && fetchedAccountId.value === accountId.value)
const activeAccountCount = computed(() => accounts.value.filter((a) => a.status === 'active').length)
const selectedCandidate = computed(() => matchingBatch.value
  ? candidates.value.find((c) => candidateKey(c) === selected.value)
  : undefined,
)
const candidateGroups = computed(() =>
  groupCandidates(candidates.value, countryBatches.value, selectedCountries.value, candidateQuery.value))
const filteredCount = computed(() => candidateGroups.value.reduce((sum, g) => sum + g.items.length, 0))
const countryErrors = computed(() => candidateGroups.value.filter((g) => g.error))
const groupSummary = computed(() => candidateGroups.value
  .map((g) => `${g.code} ${g.error ? '失败' : g.assignment === 'random' ? (g.total ? '随机' : '0') : g.total}`).join(' · '))
const selectedRandom = computed(() => !!selectedCandidate.value && isRandomCandidate(selectedCandidate.value))
const summaryPhone = computed(() => !selectedCandidate.value
  ? '未选择'
  : selectedRandom.value
    ? RANDOM_SUMMARY
    : formatPhone(selectedCandidate.value.phone_number, selectedCandidate.value.phone_display))
const fetchLabel = computed(() => !matchingBatch.value || !candidates.value.length
  ? '拉取号码'
  : selectedCountries.value.includes('CA') ? '换一批号码' : '重新拉取')
const summaryCountry = computed(() => selectedCandidate.value
  ? countryLabel(selectedCandidate.value.country_code)
  : selectedCountries.value.map((code) => countryLabel(code)).join(' + '))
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

function groupMeta(group: CandidateGroup<Candidate>) {
  if (group.error) return '拉取失败'
  if (group.assignment === 'random') {
    const pool = group.availableCount !== null && group.availableCount > 1
      ? ` · ${group.availableCount} 个可分配` : ''
    return `随机分配 · 不可挑选${pool}`
  }
  return `${group.total} 个号码`
}

function candidateAriaLabel(candidate: Candidate) {
  return isRandomCandidate(candidate)
    ? `${countryLabel(candidate.country_code)}随机分配，不可挑选具体号码，支付后确认`
    : `${countryLabel(candidate.country_code)} ${formatPhone(candidate.phone_number, candidate.phone_display)}`
}

function packageSummary(candidate: Candidate) {
  const count = candidate.packages.filter((p) => !p.already_bought).length
  return count ? `${count} 个可选套餐` : '暂不可购'
}

let accountsSeq = 0
let numbersSeq = 0
let submitSeq = 0
let checkSeq = 0

async function loadAccounts() {
  if (loadingAccounts.value && accounts.value.length) return
  const ticket = ++accountsSeq
  loadingAccounts.value = true
  accountsError.value = ''
  try {
    const data = await apiGet<Paged<Account>>('/admin/accounts', { page: 1, size: 100, has_numbers: false })
    if (ticket !== accountsSeq) return
    // 服务端已按“未持有号码”过滤；前端再过滤一次，避免旧接口返回已占号账号。
    const free = data.items.filter((a) => !a.numbers_count)
    accounts.value = free
    if (accountId.value === null || !free.some((a) => a.id === accountId.value)) {
      accountId.value = free.find((a) => a.status === 'active')?.id ?? null
    }
  } catch (err) {
    if (ticket !== accountsSeq) return
    accountsError.value = err instanceof ApiError ? err.message : '加载账号失败'
  } finally {
    if (ticket === accountsSeq) loadingAccounts.value = false
  }
}

function resetBatch() {
  numbersSeq++ // 在途的拉取响应作废，账号/国家切换后不得回填旧批次。
  candidates.value = []
  countryBatches.value = []
  selected.value = ''
  packageId.value = ''
  fetchedAt.value = null
  fetchedCountries.value = null
  fetchedAccountId.value = null
  numbersError.value = ''
  error.value = ''
  candidateQuery.value = ''
}

watch(requestCountries, resetBatch)

function toggleSelectedCountry(code: CountryCode) {
  if (loadingNumbers.value || ordering.value) return
  selectedCountries.value = toggleCountry(selectedCountries.value, code)
}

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
  const markets = requestCountries.value
  const force = matchingBatch.value && candidates.value.length > 0
  const ticket = ++numbersSeq
  loadingNumbers.value = true
  numbersError.value = ''
  error.value = ''
  try {
    const data = await apiGet<AvailableNumbers>(`/admin/accounts/${id}/available-numbers`, {
      countries: markets, limit: 30, nocache: force ? 1 : undefined,
    })
    // 过期响应（账号/国家已切换或已发起更新的拉取）直接丢弃，不回填、不改选中。
    if (ticket !== numbersSeq || accountId.value !== id || requestCountries.value !== markets) return
    // 旧后端可能不带 country_code/countries：按请求国家兜底标注，单国时准确、多选时不误标分组外号码。
    const fallback = selectedCountries.value.length === 1 ? selectedCountries.value[0] : ''
    candidates.value = (data.items ?? []).map((item) => ({
      ...item,
      country_code: normalizeCountryCode(item.country_code) || fallback,
    }))
    countryBatches.value = data.countries?.length
      ? data.countries
      : selectedCountries.value.map((code) => ({
          country_code: code,
          count: candidates.value.filter((c) => c.country_code === code).length,
          error: null,
        }))
    candidateQuery.value = ''
    fetchedAt.value = data.fetched_at
    fetchedCountries.value = markets
    fetchedAccountId.value = id
    const preferred = pickDefaultCandidate(candidates.value, hasPackage)
    selected.value = preferred ? candidateKey(preferred) : ''
    setDefaultPackage()
  } catch (err) {
    if (ticket !== numbersSeq) return
    // Drop the selection on failure so stale prices cannot be used to order.
    resetBatch()
    numbersError.value = err instanceof ApiError ? err.message : '请重新拉取号码。'
  } finally {
    if (ticket === numbersSeq) loadingNumbers.value = false
  }
}

async function submit() {
  if (!canOrder.value || accountId.value === null || !selectedCandidate.value || !selectedPkg.value) return
  const ticket = ++submitSeq
  const account = accountId.value
  const candidate = selectedCandidate.value
  const pkg = selectedPkg.value
  ordering.value = true
  error.value = ''
  checkResult.value = ''
  try {
    const created = await apiPost<OrderCreated>('/admin/orders', {
      account_id: account,
      // US/AU 随机分配传空字符串，CA 传具体号码。
      phone_number: orderPhoneNumber(candidate),
      country: normalizeCountryCode(candidate.country_code) || selectedCountries.value[0],
      package_id: pkg.id,
      pay_method_id: 2,
    })
    if (ticket !== submitSeq) return
    order.value = created
    await nextTick()
    paymentPanel.value?.querySelector<HTMLElement>('h2')?.focus()
  } catch (err) {
    if (ticket !== submitSeq) return
    error.value = err instanceof ApiError ? `${err.message}（${err.code}）` : '下单失败'
  } finally {
    if (ticket === submitSeq) ordering.value = false
  }
}

async function check() {
  if (!order.value || order.value.status === 'paid' || checking.value) return
  const ticket = ++checkSeq
  const orderNo = order.value.order_no
  checking.value = true
  checkResult.value = ''
  try {
    const data = await apiPost<OrderCheckResult>(`/admin/orders/${orderNo}/check`)
    if (ticket !== checkSeq || order.value?.order_no !== orderNo) return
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
    if (ticket !== checkSeq) return
    checkTone.value = 'bad'
    checkResult.value = err instanceof ApiError ? err.message : '查询支付状态失败'
  } finally {
    if (ticket === checkSeq) checking.value = false
  }
}

async function resetOrder() {
  if (checking.value || ordering.value) return
  checkSeq++
  submitSeq++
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
.source-form, .candidate-pick { display: grid; gap: 12px; padding: var(--step-pad); }
.source-form { align-items: start; }
.fetch-action { margin-top: 26px; }
.source-form { grid-template-columns: minmax(0, 1fr) minmax(0, 15em) auto; }
.source-field { display: grid; min-width: 0; gap: 5px; }
.field-name { font-weight: 600; font-size: var(--fs-13, 13px); }
.long-field { grid-column: 1 / -1; }
.text-link { color: var(--acc); text-decoration: underline; text-underline-offset: 3px; display: inline-flex; align-items: center; min-height: 40px; }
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
  display: grid; max-height: min(520px, 62dvh); overflow: auto; margin: 0; padding: 0;
  border: 1px solid var(--line); border-radius: var(--r-sm); background: var(--surface);
  scrollbar-gutter: stable;
}
.candidate-row {
  display: grid; grid-template-columns: auto minmax(0, 1fr) auto auto auto;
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

/* CA/US/AU 多选与分组 */
.country-field { border: 0; padding: 0; margin: 0; min-inline-size: 0; }
.country-field legend { padding: 0; margin-bottom: 5px; }
.country-toggle { display: flex; flex-wrap: wrap; gap: 8px; }
.country-chip {
  display: inline-flex; align-items: center; gap: 7px; min-height: 44px;
  padding: 7px 12px; border: 1px solid var(--control-line); border-radius: var(--r-sm);
  background: var(--surface); color: var(--ink-2); font-size: var(--fs-13); font-weight: 600;
  cursor: pointer; transition: border-color var(--t), background var(--t), color var(--t);
}
.country-chip:hover { border-color: var(--acc); }
.country-chip.active { border-color: var(--acc); background: var(--acc-soft); color: var(--acc); }
.country-chip:has(:focus-visible) { outline: 2px solid var(--focus-color, var(--acc)); outline-offset: 2px; }
.country-chip:has(:disabled) { cursor: not-allowed; opacity: .72; }
.country-chip input { width: 17px; height: 17px; margin: 0; accent-color: var(--acc); flex: none; }
.country-code { font-size: var(--fs-11); letter-spacing: .06em; }
.country-mode {
  padding: 1px 6px; border-radius: var(--r-xs); background: var(--muted-surface);
  color: var(--ink-2); font-size: var(--fs-11); font-weight: 650; white-space: nowrap;
}
.country-chip.active .country-mode { background: var(--surface); color: var(--acc); }
.candidate-row.random-card { background: var(--muted-surface); }
.candidate-row.random-card.selected { background: var(--acc-soft); }
.candidate-row.random-card .candidate-main strong { letter-spacing: .02em; }
.country-hint { margin-top: 5px; font-size: var(--fs-12); }
.country-badge {
  padding: 2px 7px; border-radius: var(--r-xs); color: var(--acc); background: var(--acc-soft);
  font-size: var(--fs-11); font-weight: 700; letter-spacing: .05em; white-space: nowrap;
}
.partial-note { align-items: center; }
.partial-note > span { flex: 1 1 22ch; min-width: 0; }
.candidate-group + .candidate-group { border-top: 1px solid var(--line-strong); }
.candidate-group-head {
  position: sticky; top: 0; z-index: 1;
  display: flex; align-items: center; flex-wrap: wrap; gap: 5px 9px;
  padding: 8px 12px; background: var(--muted-surface); border-bottom: 1px solid var(--line);
  font-size: var(--fs-13);
}
.candidate-group-head .faint { font-size: var(--fs-12); }
.candidate-group-error {
  display: flex; align-items: flex-start; gap: 7px; padding: 12px;
  color: var(--bad); background: var(--bad-soft); font-size: var(--fs-13); overflow-wrap: anywhere;
}
.candidate-group-error > svg { flex: none; margin-top: 2px; }
@container (max-width: 850px) {
  .source-form { grid-template-columns: minmax(0, 1fr) auto; }
  .account-field { grid-column: 1 / -1; }
  .country-field { min-width: 0; }
}
@container (max-width: 640px) {
  .purchase-columns { grid-template-columns: minmax(0, 1fr); }
  .source-form { grid-template-columns: minmax(0, 1fr); }
  .fetch-action { margin-top: 0; width: 100%; }
  .purchase-progress li { padding-inline: 6px; }
  .summary-sheet { position: static; }
  .candidate-toolbar { flex-direction: column; align-items: stretch; }
  .candidate-toolbar :deep(.inp) { width: 100%; }
  .candidate-row { grid-template-columns: auto minmax(0, 1fr) auto auto; }
  .candidate-badge { grid-column: 2 / -1; justify-self: start; }
  .candidate-price { grid-column: 4; grid-row: 1; }
}
@container (min-width: 641px) {
  .summary-sheet { position: sticky; top: 18px; }
}
@media (pointer: coarse) {
  .purchase :is(.btn, select) { min-height: 44px; }
}
</style>

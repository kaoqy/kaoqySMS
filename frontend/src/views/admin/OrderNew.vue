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
      <h2 class="section-title payment-heading" tabindex="-1">{{ order.status === 'paid' ? (isDialOrder(order) ? '号码已认领' : '支付已确认') : isDialOrder(order) ? '认领确认中' : '订单与付款' }}</h2>
      <template v-if="order.status === 'paid'">
        <p class="notice ok" role="status"><Icon name="checkCircle" :size="17" /> {{ checkResult || (isDialOrder(order) ? 'Dial 号码已认领激活。' : '支付已确认。') }}</p>
        <p class="faint">订单号 <span class="mono">{{ order.order_no }}</span>
          <ProviderBadge :provider="order.provider" :name="providerState.nameOf(order.provider)" /></p>
      </template>
      <template v-else>
        <PaymentTicket :order="order" :provider-name="providerState.nameOf(order.provider)" />
        <p v-if="checkResult" class="notice" :class="checkTone" :role="checkTone === 'bad' ? 'alert' : 'status'">{{ checkResult }}</p>
        <p v-else class="faint pay-note">{{ isDialOrder(order) ? 'Dial 认领无需付款，正在自动确认激活；若未完成可点「确认认领」重试。' : '付款后回到这里，点击「已完成支付」确认结果。' }}</p>
      </template>
      <div class="footer-actions">
        <AppButton variant="ghost" :disabled="checking" @click="resetOrder">
          <template #icon><Icon name="arrowLeft" :size="15" /></template>
          重新选号
        </AppButton>
        <RouterLink v-if="order.status === 'paid'" to="/admin/numbers" class="btn btn-primary">去「我的号码」查看</RouterLink>
        <AppButton v-else variant="outline" :loading="checking" @click="check">
          <template #icon><Icon name="checkCircle" :size="15" /></template>
          {{ isDialOrder(order) ? '确认认领' : '已完成支付' }}
        </AppButton>
        <RouterLink v-if="order.status !== 'paid'" to="/admin/orders" class="btn btn-ghost">去订单清单</RouterLink>
      </div>
    </div>

    <div v-else class="purchase-columns">
      <div class="purchase-form" ref="selectionPanel">
        <section class="step" aria-labelledby="purchase-source-title">
          <header class="step-head">
            <p class="eyebrow">01 / SOURCE</p>
            <h2 id="purchase-source-title" class="section-title" tabindex="-1">选择上游、账号与国家</h2>
            <p class="faint">先选上游插件，再选账号（已占号账号自动过滤）。Dial 不在此选号：添加账号即自动同步领取号码。国家选项来自插件声明，可多选同屏分组拉取；随机分配国家不可挑选具体号码。</p>
          </header>
          <DeskState v-if="accountsError" kind="error" title="无法读取账号池" :hint="accountsError">
            <template #action><AppButton size="sm" variant="outline" @click="loadAccounts">重试</AppButton></template>
          </DeskState>
          <DeskState v-else-if="loadingAccounts" kind="loading" icon="clock" title="正在读取账号池…" />
          <div v-if="!accountsError && !loadingAccounts" class="provider-pick">
            <div class="source-field">
              <span class="field-name">上游插件</span>
              <select class="form-select" :value="selectedProviderId" :disabled="loadingNumbers || ordering"
                aria-label="上游插件" @change="pickProvider">
                <option value="">全部上游（账号按插件分组）</option>
                <option v-for="provider in orderProviders" :key="provider.id"
                  :value="provider.id" :disabled="!provider.enabled">
                  {{ provider.name }}{{ provider.enabled ? '' : '（已停用，不可选择）' }}
                </option>
              </select>
            </div>
            <p v-if="providerState.error.value" class="faint country-hint">
              上游插件清单读取失败（{{ providerState.error.value }}），暂按账号所属插件分组、内置国家展示。
            </p>
            <p v-else-if="disabledProviders.length" class="faint country-hint">
              已停用插件（{{ disabledProviders.map((provider) => provider.name).join('、') }}）不可选号下单，可在设置页重新启用。
            </p>
          </div>
          <DeskState v-if="!accountsError && !loadingAccounts && !filteredAccounts.length" icon="users" title="没有可下单的账号"
            :hint="selectedProviderId ? '该上游下没有未持有号码的账号；可切换上游，或先在账号池为该上游添加账号。' : '持有号码的账号已自动过滤；可先在账号池添加账号，或收回账号下的号码后再来选号。Dial 添加账号即领取号码，不走选号。'">
            <template #action><RouterLink to="/admin/accounts" class="btn btn-outline btn-sm">去账号池</RouterLink></template>
          </DeskState>
          <form v-if="!accountsError && !loadingAccounts && filteredAccounts.length" class="source-form" @submit.prevent="loadNumbers">
            <div class="source-field account-field">
              <span class="field-name">下单账号</span>
              <select class="form-select" :value="accountId ?? ''" :disabled="loadingNumbers || ordering || !activeAccountCount" aria-label="下单账号" @change="pickAccount">
                <option v-if="accountId === null" value="" disabled>没有可用账号</option>
                <optgroup v-for="group in accountGroups" :key="group.providerId"
                  :label="group.enabled === false ? `${group.name}（已停用）` : group.name">
                  <option v-for="a in group.items" :key="a.id" :value="a.id"
                    :disabled="a.status !== 'active' || group.enabled === false">
                    #{{ a.id }} {{ a.email }} · {{ statusMeta(a.status).label }}<template v-if="a.balance != null"> · 余额 {{ a.balance }}</template>
                  </option>
                </optgroup>
              </select>
            </div>
            <fieldset class="source-field country-field" :disabled="loadingNumbers || ordering">
              <legend class="field-name">国家（可多选）</legend>
              <div class="country-toggle" role="group" aria-label="选择国家" aria-describedby="country-toggle-hint">
                <label v-for="c in availableCountries" :key="c.code" class="country-chip"
                  :class="{ active: selectedCountries.includes(c.code) }">
                  <input type="checkbox" :checked="selectedCountries.includes(c.code)"
                    :disabled="loadingNumbers || ordering || (selectedCountries.length === 1 && selectedCountries.includes(c.code))"
                    :aria-label="`${c.name} ${c.code}`" @change="toggleSelectedCountry(c.code)" />
                  <span>{{ c.name }}</span><span class="mono country-code">{{ c.code }}</span><span v-if="c.assignment === 'random'" class="country-mode">随机</span>
                </label>
              </div>
              <p id="country-toggle-hint" class="faint country-hint">{{ countryHint }}</p>
            </fieldset>
            <AppButton type="submit" variant="primary" :loading="loadingNumbers" :disabled="accountId === null || ordering || providerDisabled || !availableCountries.length" class="fetch-action">
              <template #icon><Icon name="refresh" :size="15" /></template>
              {{ fetchLabel }}
            </AppButton>
            <p v-if="providerDisabled" class="notice warn long-field" role="alert">
              上游 {{ effectiveProviderName }} 已停用，不能选号下单；请切换上游或在设置页重新启用。
            </p>
            <p v-else-if="!availableCountries.length" class="notice warn long-field" role="alert">
              上游 {{ effectiveProviderName }} 未声明支持国家，无法选号。
            </p>
            <p v-else-if="!activeAccountCount" class="faint long-field">当前没有正常账号。<RouterLink to="/admin/accounts" class="text-link">去账号池查看</RouterLink></p>
          </form>
        </section>

        <section class="step" aria-labelledby="purchase-selection-title" :aria-busy="loadingNumbers">
          <header class="step-head step-head-with-meta">
            <div>
              <p class="eyebrow">02 / SELECTION</p>
              <h2 id="purchase-selection-title" class="section-title">选择号码与套餐</h2>
              <p class="faint">已购套餐不可重复购买；随机分配国家不可挑选具体号码，支付后确认实际号码。</p>
            </div>
            <p v-if="matchingBatch && fetchedAt" class="faint batch-time mono">本批 {{ shortTime(fetchedAt) }}</p>
          </header>

          <DeskState v-if="numbersError" kind="error" title="号码拉取失败" :hint="numbersError">
            <template #action><AppButton size="sm" variant="outline" :disabled="accountId === null || ordering" @click="loadNumbers">重试</AppButton></template>
          </DeskState>
          <DeskState v-else-if="loadingNumbers" kind="loading" icon="clock" title="正在拉取可选号码与随机选项…" />
          <DeskState v-else-if="!matchingBatch" icon="phone" title="尚未拉取当前号码批次" hint="确认账号与国家后，点击「拉取号码」。" />
          <DeskState v-else-if="!candidates.length && !countryErrors.length" icon="search" title="当前没有可选号码或随机选项" :hint="batchHint || '可以重新拉取，或调整国家选择后再试。'">
            <template #action><AppButton size="sm" variant="outline" :disabled="accountId === null || ordering" @click="loadNumbers">重新拉取</AppButton></template>
          </DeskState>

          <div v-else class="candidate-pick">
            <div class="candidate-toolbar">
              <div class="candidate-title">
                <span class="field-name">可选号码与随机选项</span>
                <p class="faint"><ProviderBadge :provider="batchProvider" :name="providerState.nameOf(batchProvider)" />
                  {{ candidates.length }} 个选项（{{ groupSummary }}）<template v-if="candidateQuery.trim()"> · 匹配 {{ filteredCount }} 个</template></p>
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
                  <Icon name="alert" :size="14" /><span>{{ group.label }}拉取失败：{{ group.error }}</span>
                  <AppButton size="sm" variant="outline" :disabled="accountId === null || ordering || loadingNumbers" @click="loadNumbers">重试</AppButton>
                </p>
                <p v-else-if="!group.items.length" class="candidate-empty faint">
                  {{ candidateQuery.trim() ? '本组没有匹配的选项。' : group.assignment === 'random' ? '本组暂无可分配的随机选项，可重新拉取再试。' : '本组暂无可选号码，可重新拉取再试。' }}
                </p>
                <label v-for="c in group.items" :key="candidateKey(c)" class="candidate-row"
                  :class="{ selected: candidateKey(c) === selected, unavailable: !isOrderableCandidate(c), 'random-card': isRandomCandidate(c) }">
                  <input v-model="selected" type="radio" name="purchase-number" :value="candidateKey(c)"
                    :disabled="ordering || !isOrderableCandidate(c)" :aria-label="candidateAriaLabel(c)" @change="setDefaultPackage" />
                  <span class="candidate-main">
                    <strong v-if="isRandomCandidate(c)" class="random-title"><Icon name="shuffle" :size="15" />{{ RANDOM_CARD_TITLE }}</strong>
                    <strong v-else class="mono">{{ formatPhone(c.phone_number, c.phone_display) }}</strong>
                    <span v-if="isRandomCandidate(c)" class="faint">不可挑选具体号码，支付后确认实际号码 · {{ packageSummary(c) }}</span>
                    <span v-else class="faint">{{ packageSummary(c) }}</span>
                  </span>
                  <span class="country-badge mono" :aria-label="`国家 ${countryLabel(c.country_code)}`">{{ normalizeCountryCode(c.country_code) }}</span>
                  <span class="candidate-price" :class="{ mono: isKnownPrice(c.buy_price), 'price-unknown': !isKnownPrice(c.buy_price) }">{{ packagePrice(c.buy_price) }}</span>
                  <span class="candidate-badge" :class="{ muted: !isOrderableCandidate(c), picked: candidateKey(c) === selected }">
                    {{ candidateKey(c) === selected ? '已选中' : isOrderableCandidate(c) ? '可购买' : '暂无套餐' }}
                  </span>
                </label>
              </section>
            </fieldset>
            <div v-if="selectedCandidate" class="selected-strip">
              <span class="eyebrow">SELECTED LINE</span>
              <strong v-if="selectedRandom">{{ RANDOM_CARD_TITLE }}</strong>
              <strong v-else class="mono">{{ formatPhone(selectedCandidate.phone_number, selectedCandidate.phone_display) }}</strong>
              <span class="country-badge mono">{{ normalizeCountryCode(selectedCandidate.country_code) }}</span>
              <ProviderBadge :provider="selectedCandidate.provider || batchProvider"
                :name="providerState.nameOf(selectedCandidate.provider || batchProvider)" />
              <span class="faint">{{ countryLabel(selectedCandidate.country_code, availableCountries) }}<template v-if="selectedRandom"> · 不可挑选具体号码，支付后确认</template> · {{ packageSummary(selectedCandidate) }}</span>
            </div>
            <fieldset v-if="selectedCandidate?.packages.length" class="packages" :disabled="ordering">
              <legend class="field-name">可用套餐</legend>
              <label v-for="p in selectedCandidate.packages" :key="p.id" class="package" :class="{ unavailable: p.already_bought, selected: packageId === p.id }">
                <input v-model="packageId" type="radio" name="purchase-package" :value="p.id" :disabled="p.already_bought" @change="error = ''" />
                <span class="package-label">{{ p.label }}<span v-if="dialPackageInfo(p.id)" class="faint package-hint"> · {{ dialPackageInfo(p.id)?.hint }}</span></span>
                <span v-if="p.already_bought" class="faint package-badge">已购</span>
                <span v-else-if="p.recommended" class="recommended package-badge">推荐</span>
                <strong :class="{ mono: isKnownPrice(p.buy_price), 'price-unknown': !isKnownPrice(p.buy_price) }">{{ packagePrice(p.buy_price) }}</strong>
              </label>
            </fieldset>
            <p v-if="isDialEffective && selectedCandidate" class="notice info package-unknown-note" role="status">
              <Icon name="info" :size="15" />
              <span>Dial 为已同步号码认领：$1.50/月从账号余额扣费，套餐时长不得超过真实到期（约 3 个月估算，充值后同步刷新）；确认后自动激活，无需付款跳转。</span>
            </p>
            <p v-if="selectedCandidate && selectedRandom && !hasPackage(selectedCandidate)" class="notice info package-unknown-note" role="status">
              <Icon name="info" :size="15" />
              <span><strong>{{ PACKAGE_UNKNOWN_LABEL }}</strong>，{{ PRICE_UNKNOWN_LABEL }}。可直接下单，下单后在支付页确认套餐与金额。</span>
            </p>
            <p v-else-if="selectedCandidate && !hasPackage(selectedCandidate)" class="notice warn" role="status">
              <Icon name="alert" :size="15" /><span>此号码没有可购买的套餐，请改选其他号码或随机分配选项。</span>
            </p>
          </div>
        </section>
      </div>

      <aside class="summary-sheet" aria-labelledby="purchase-summary-title">
        <p class="eyebrow">03 / REVIEW</p>
        <h2 id="purchase-summary-title" class="section-title">订单摘要</h2>
        <dl class="summary-lines">
          <div><dt>上游</dt><dd>{{ effectiveProviderName }}</dd></div>
          <div><dt>账号</dt><dd class="mono">{{ accountLabel }}</dd></div>
          <div><dt>国家</dt><dd>{{ summaryCountry }}</dd></div>
          <div><dt>号码</dt><dd :class="{ mono: !selectedRandom }">{{ summaryPhone }}</dd></div>
          <div><dt>套餐</dt><dd>{{ summaryPackage }}</dd></div>
        </dl>
        <div class="summary-total">
          <span>套餐标价</span>
          <strong :class="{ mono: summaryPriceKnown, 'price-unknown': !!selectedCandidate && !summaryPriceKnown }">{{ summaryPrice }}</strong>
        </div>
        <p v-if="error" class="notice bad" role="alert"><Icon name="alert" :size="15" /> <span>{{ error }}</span></p>
        <AppButton block variant="primary" :loading="ordering || checking" :disabled="!canOrder" @click="submit">
          <template #icon><Icon name="wallet" :size="16" /></template>
          {{ isDialEffective ? '确认认领并激活' : '下单并生成支付链接' }}
        </AppButton>
        <p v-if="selectedRandom" class="faint pay-note">{{ summaryCountry }}号码由系统随机分配，不可挑选具体号码，支付后确认实际号码。</p>
        <p class="faint pay-note">{{ isDialEffective ? '认领不产生真实付款；号码费用已按月从 Dial 账号余额扣除。' : '此操作只创建订单，不会自动扣款。实际支付金额以下单后的渠道金额为准。' }}</p>
      </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { useMessage } from '@/feedback'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import DeskState from '@/components/admin/DeskState.vue'
import Icon from '@/components/Icon.vue'
import PaymentTicket from '@/components/admin/PaymentTicket.vue'
import ProviderBadge from '@/components/admin/ProviderBadge.vue'
import { apiGet, apiPost, ApiError } from '@/api/client'
import type { Account, AvailableCountry, AvailableNumbers, Candidate, OrderCheckResult, OrderCreated, Paged } from '@/api/types'
import {
  COUNTRIES, DEFAULT_SELECTED_COUNTRIES, PACKAGE_UNKNOWN_LABEL, PRICE_UNKNOWN_LABEL,
  RANDOM_CARD_TITLE, RANDOM_SUMMARY, canOrderCandidate, candidateKey, countriesParam,
  countryLabel, groupCandidates, hasBuyablePackage, isKnownPrice, isOrderableCandidate,
  isRandomAssignmentNotice, isRandomCandidate, normalizeCountryCode, orderPackageId,
  orderPhoneNumber, packageSummaryLabel, pickDefaultCandidate, priceLabel,
  randomFallbackCountries, toggleCountry,
  type CandidateGroup,
} from '@/utils/candidates'
import { useProviders } from '@/composables/useProviders'
import {
  groupByProvider, providerById, providerCountries, providerIdOf,
} from '@/utils/providers'
import { statusMeta } from '@/utils/labels'
import { dialPackageInfo, friendlyDialOrderError, isDialOrder, isDialProvider } from '@/utils/dial'
import { formatAmount, formatPhone } from '@/utils/format'
import { shortTime } from '@/utils/time'

const message = useMessage()
const accounts = ref<Account[]>([])
const loadingAccounts = ref(true)
const accountsError = ref('')
const accountId = ref<number | null>(null)
const providerState = useProviders()
/** 先选的上游插件；空 = 全部上游（账号按插件分组选择）。 */
const selectedProviderId = ref('')
const selectedCountries = ref<string[]>([...DEFAULT_SELECTED_COUNTRIES])
const batchProvider = ref('')
const batchHint = ref('')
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

const stages = ['上游、账号与国家', '号码与套餐', '确认与激活']
// Dial 注册/添加账号即领取号码，不做选号下单入口。
const orderProviders = computed(() =>
  providerState.providers.value.filter((provider) => !isDialProvider(provider.id)))
const filteredAccounts = computed(() => selectedProviderId.value
  ? accounts.value.filter((a) => providerIdOf(a) === selectedProviderId.value)
  : accounts.value)
const accountGroups = computed(() =>
  groupByProvider(filteredAccounts.value, providerState.providers.value))
const disabledProviders = computed(() =>
  orderProviders.value.filter((provider) => !provider.enabled))
const currentAccount = computed(() => accounts.value.find((a) => a.id === accountId.value))
/** 生效上游：先选的插件优先，否则跟随所选账号所属插件。 */
const effectiveProviderId = computed(() =>
  selectedProviderId.value || (currentAccount.value ? providerIdOf(currentAccount.value) : ''))
const effectiveProvider = computed(() =>
  providerById(providerState.providers.value, effectiveProviderId.value))
const effectiveProviderName = computed(() =>
  effectiveProviderId.value ? providerState.nameOf(effectiveProviderId.value) : '未选择')
const providerDisabled = computed(() => effectiveProvider.value?.enabled === false)
const isDialEffective = computed(() => isDialProvider(effectiveProviderId.value))
/** 国家选项来自插件声明；清单未加载/插件未声明时回落内置三国（旧后端兼容）。 */
const availableCountries = computed(() => {
  const declared = providerCountries(effectiveProvider.value)
  if (declared.length) return declared
  return effectiveProvider.value ? [] : COUNTRIES.map((c) => ({
    code: c.code as string, name: c.name, assignment: c.assignment as string,
  }))
})
const countryHint = computed(() => {
  const random = availableCountries.value.filter((c) => c.assignment === 'random')
  const picked = availableCountries.value.filter((c) => c.assignment !== 'random')
  const parts = ['至少选一个；多国同屏分组展示。']
  if (picked.length) parts.push(`${picked.map((c) => c.name).join('、')}可挑具体号码。`)
  if (random.length) parts.push(`${random.map((c) => c.name).join('、')}随机分配、不可挑选。`)
  return parts.join('')
})
const requestCountries = computed(() =>
  countriesParam(selectedCountries.value, availableCountries.value))
const matchingBatch = computed(() =>
  fetchedCountries.value === requestCountries.value && fetchedAccountId.value === accountId.value)
const activeAccountCount = computed(() => filteredAccounts.value.filter((a) =>
  a.status === 'active'
  && providerById(providerState.providers.value, providerIdOf(a))?.enabled !== false).length)
const selectedCandidate = computed(() => matchingBatch.value
  ? candidates.value.find((c) => candidateKey(c) === selected.value)
  : undefined,
)
const candidateGroups = computed(() => groupCandidates(
  candidates.value, countryBatches.value, selectedCountries.value,
  candidateQuery.value, availableCountries.value))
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
  : availableCountries.value.some((c) =>
      c.assignment !== 'random' && selectedCountries.value.includes(c.code))
    ? '换一批号码' : '重新拉取')
const summaryCountry = computed(() => selectedCandidate.value
  ? countryLabel(selectedCandidate.value.country_code, availableCountries.value)
  : selectedCountries.value.map((code) => countryLabel(code, availableCountries.value)).join(' + '))
const selectedPkg = computed(() => selectedCandidate.value?.packages.find((p) => p.id === packageId.value && !p.already_bought))
const summaryPackage = computed(() => selectedPkg.value?.label
  ?? (selectedRandom.value ? PACKAGE_UNKNOWN_LABEL : '未选择'))
/** 摘要金额：优先选中套餐价，其次候选项价；都未知时说清以支付页为准，不显示 $0。 */
const summaryPriceValue = computed(() => selectedPkg.value?.buy_price ?? selectedCandidate.value?.buy_price ?? null)
const summaryPriceKnown = computed(() => isKnownPrice(summaryPriceValue.value))
const summaryPrice = computed(() => !selectedCandidate.value
  ? '—'
  : priceLabel(summaryPriceValue.value, (v) => formatAmount(v, 'USD')))
const accountLabel = computed(() => {
  const a = accounts.value.find((x) => x.id === accountId.value)
  return a ? `#${a.id} ${a.email}` : '未选择'
})
// 随机项无套餐也可下单（package_id 不传）；挑选项仍必须选中可购套餐。
const canOrder = computed(() => accountId.value !== null
  && !providerDisabled.value
  && canOrderCandidate(selectedCandidate.value, packageId.value)
  && !loadingNumbers.value && !ordering.value && !order.value)
const activeStep = computed(() => order.value || canOrder.value || ordering.value ? 3 : matchingBatch.value ? 2 : 1)

function packagePrice(value: number | null | undefined) {
  return priceLabel(value, (v) => formatAmount(v, 'USD'))
}

function hasPackage(candidate: Candidate) {
  return hasBuyablePackage(candidate)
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
  if (!isRandomCandidate(candidate)) {
    return `${countryLabel(candidate.country_code, availableCountries.value)} ${formatPhone(candidate.phone_number, candidate.phone_display)}`
  }
  const extras = [
    hasPackage(candidate) ? '' : PACKAGE_UNKNOWN_LABEL,
    isKnownPrice(candidate.buy_price) ? '' : PRICE_UNKNOWN_LABEL,
  ].filter(Boolean).join('，')
  return `${countryLabel(candidate.country_code, availableCountries.value)}${RANDOM_CARD_TITLE}，不可挑选具体号码，支付后确认${extras ? `，${extras}` : ''}`
}

function packageSummary(candidate: Candidate) {
  return packageSummaryLabel(candidate)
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
    const data = await apiGet<Paged<Account>>('/admin/accounts', { page: 1, size: 200 })
    if (ticket !== accountsSeq) return
    // 已占号账号过滤；Dial 添加账号即领取号码，不进选号下单。
    const free = data.items.filter((a) => !a.numbers_count && !isDialProvider(a.provider))
    accounts.value = free
    const pool = selectedProviderId.value
      ? free.filter((a) => providerIdOf(a) === selectedProviderId.value)
      : free
    if (accountId.value === null || !pool.some((a) => a.id === accountId.value)) {
      accountId.value = pool.find((a) => a.status === 'active'
        && providerById(providerState.providers.value, providerIdOf(a))?.enabled !== false)?.id ?? null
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
  batchProvider.value = ''
  batchHint.value = ''
  numbersError.value = ''
  error.value = ''
  candidateQuery.value = ''
}

watch(requestCountries, resetBatch)

// 切换生效上游（选插件或换账号跨插件）：国家重置为该插件声明全集，旧批次作废。
watch(effectiveProviderId, (next, previous) => {
  if (next === previous) return
  selectedCountries.value = availableCountries.value.map((c) => c.code)
  resetBatch()
})
// 插件清单后到时，若当前国家选择不在声明内（如声明只有 US），重置为声明全集。
watch(() => availableCountries.value.map((c) => c.code).join(','), () => {
  const codes = availableCountries.value.map((c) => c.code)
  if (codes.length && selectedCountries.value.some((code) => !codes.includes(code))) {
    selectedCountries.value = codes
  }
})

function toggleSelectedCountry(code: string) {
  if (loadingNumbers.value || ordering.value) return
  selectedCountries.value = toggleCountry(selectedCountries.value, code, availableCountries.value)
}

function pickProvider(event: Event) {
  const id = (event.target as HTMLSelectElement).value
  if (loadingNumbers.value || ordering.value || id === selectedProviderId.value) return
  if (id && providerById(providerState.providers.value, id)?.enabled === false) return
  selectedProviderId.value = id
  const pool = id
    ? accounts.value.filter((a) => providerIdOf(a) === id)
    : accounts.value
  if (!pool.some((a) => a.id === accountId.value && a.status === 'active')) {
    accountId.value = pool.find((a) => a.status === 'active'
      && providerById(providerState.providers.value, providerIdOf(a))?.enabled !== false)?.id ?? null
  }
  resetBatch()
}

function pickAccount(event: Event) {
  const id = Number((event.target as HTMLSelectElement).value)
  if (loadingNumbers.value || ordering.value || id === accountId.value) return
  const target = accounts.value.find((a) => a.id === id && a.status === 'active')
  if (!target) return
  if (providerById(providerState.providers.value, providerIdOf(target))?.enabled === false) return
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
  if (providerDisabled.value || !availableCountries.value.length) return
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
    // packages 可能为空/缺失、buy_price 可能为 null（价格未知），统一归一化后再渲染。
    const fallback = selectedCountries.value.length === 1 ? selectedCountries.value[0] : ''
    const items: Candidate[] = (data.items ?? []).map((item) => ({
      ...item,
      provider: item.provider || data.provider || effectiveProviderId.value,
      phone_number: item.phone_number ?? '',
      phone_display: item.phone_display ?? '',
      buy_price: item.buy_price ?? null,
      packages: item.packages ?? [],
      country_code: normalizeCountryCode(item.country_code) || fallback,
    }))
    const batches: AvailableCountry[] = data.countries?.length
      ? data.countries.map((b) => ({ ...b }))
      : selectedCountries.value.map((code) => ({
          country_code: code,
          count: items.filter((c) => c.country_code === code).length,
          error: null,
        }))
    // 防御旧后端：error 里写「将为用户随机分配号码」不是拉取失败。
    // 补一张可选的随机分配卡（无套餐、价格未知，可直接下单），并清掉该组 error，
    // 不再显示红色失败条；真失败文案不命中，保留失败+重试样式。
    for (const code of randomFallbackCountries(items, batches, selectedCountries.value, availableCountries.value)) {
      items.push({
        provider: data.provider || effectiveProviderId.value,
        phone_number: '', phone_display: '随机分配', buy_price: null,
        country_code: code, assignment: 'random', packages: [],
      })
    }
    for (const batch of batches) {
      if (isRandomAssignmentNotice(batch.error)) {
        batch.error = null
        batch.assignment = 'random'
        batch.count = Math.max(batch.count ?? 0,
          items.filter((c) => c.country_code === normalizeCountryCode(batch.country_code)).length)
      }
    }
    candidates.value = items
    batchHint.value = data.hint ?? ''
    batchProvider.value = data.provider || effectiveProviderId.value
    countryBatches.value = batches
    candidateQuery.value = ''
    fetchedAt.value = data.fetched_at
    fetchedCountries.value = markets
    fetchedAccountId.value = id
    const preferred = pickDefaultCandidate(candidates.value, isOrderableCandidate)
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
  if (!canOrder.value || accountId.value === null || !selectedCandidate.value) return
  const ticket = ++submitSeq
  const account = accountId.value
  const candidate = selectedCandidate.value
  // 随机项无套餐时为 undefined：请求体省略 package_id，由后端选最低价或报 NO_PACKAGE。
  const pkgId = orderPackageId(candidate, packageId.value)
  ordering.value = true
  error.value = ''
  checkResult.value = ''
  try {
    const created = await apiPost<OrderCreated>('/admin/orders', {
      account_id: account,
      // US/AU 随机分配传空字符串，CA 传具体号码。
      phone_number: orderPhoneNumber(candidate),
      country: normalizeCountryCode(candidate.country_code) || selectedCountries.value[0],
      ...(pkgId !== undefined ? { package_id: pkgId } : {}),
      pay_method_id: 2,
    })
    if (ticket !== submitSeq) return
    order.value = created
    await nextTick()
    paymentPanel.value?.querySelector<HTMLElement>('h2')?.focus()
    // Dial 伪支付：不跳支付页，下单后自动 check_paid 激活认领。
    if (isDialOrder(created) && created.status !== 'paid') await check()
  } catch (err) {
    if (ticket !== submitSeq) return
    error.value = friendlyDialOrderError(
      err instanceof ApiError ? `${err.message}（${err.code}）` : '下单失败')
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
    order.value = { ...order.value, status: data.status, provider: data.provider || order.value.provider }
    if (data.status === 'paid') {
      const dial = isDialOrder(order.value)
      checkResult.value = dial
        ? 'Dial 号码已认领激活，可在「我的号码」查看真实到期倒计时与发短信配额。'
        : '支付成功，号码已进入「我的号码」。'
      message.success(dial ? '认领成功' : '支付成功')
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

onMounted(() => { void providerState.load(); void loadAccounts() })
</script>

<style scoped>
.purchase { display: grid; gap: 18px; min-width: 0; container-type: inline-size; --step-pad: clamp(14px, 2.5vw, 24px); }
.purchase-progress { border: 1px solid var(--line); border-radius: var(--r-lg); background: var(--surface); box-shadow: var(--sh-1); overflow: clip; }
.purchase-progress ol { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); }
.purchase-progress li {
  padding: 10px 12px;
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 1px 7px;
  min-width: 0;
  border-bottom: 3px solid transparent;
  color: var(--ink-2);
  font-size: var(--fs-13, 13px);
}
.purchase-progress li + li { border-inline-start: 1px solid var(--line); }
.purchase-progress li[aria-current='step'] { color: var(--acc); background: var(--acc-soft-2); border-bottom-color: currentColor; font-weight: 700; }
.step-index { font-size: var(--fs-12, 12px); }
.purchase-columns { display: grid; grid-template-columns: minmax(0, 1.65fr) minmax(0, 1fr); gap: 18px; align-items: start; }
.purchase-form, .summary-sheet, .payment-sheet {
  min-width: 0;
  border: 1px solid var(--line);
  border-radius: var(--r-xl);
  background: var(--surface);
  box-shadow: var(--sh-1);
}
.purchase-form { overflow: clip; }
.step + .step { border-top: 1px solid var(--line); }
.step-head { padding: var(--step-pad) var(--step-pad) 0; }
.step-head-with-meta { display: flex; align-items: flex-end; justify-content: space-between; flex-wrap: wrap; gap: 6px 10px; }
.step-head h2, .summary-sheet h2 { margin: 3px 0 4px; }
.step-head .faint, .pay-note, .source-form .faint { font-size: var(--fs-13, 13px); line-height: var(--lh-snug); }
.step :deep(.desk-state) { margin: var(--step-pad); }
.source-form, .candidate-pick { display: grid; gap: 14px; padding: var(--step-pad); }
.provider-pick { display: grid; gap: 6px; padding: var(--step-pad) var(--step-pad) 0; }
.source-form { align-items: start; }
.fetch-action { margin-top: 26px; min-height: 44px; }
.source-form { grid-template-columns: minmax(0, 1.05fr) minmax(0, 20em) auto; }
.source-field { display: grid; min-width: 0; gap: 6px; }
.field-name { font-weight: 650; font-size: var(--fs-13, 13px); }
.long-field { grid-column: 1 / -1; }
.text-link { color: var(--acc); text-decoration: underline; text-underline-offset: 3px; display: inline-flex; align-items: center; min-height: 40px; }

/* 套餐：卡片行，选中态边框+底色 */
.packages { display: grid; gap: 8px; min-inline-size: 0; border: 0; padding: 0; margin: 0; }
.packages legend { padding: 0; margin-bottom: 2px; float: left; width: 100%; }
.package {
  display: flex; align-items: center; flex-wrap: wrap; gap: 5px 10px;
  border: 1px solid var(--line); border-radius: var(--r-md);
  min-height: 48px; padding: 9px 12px;
  cursor: pointer; overflow-wrap: anywhere;
  transition: border-color var(--t), background var(--t);
}
.package:hover:not(.unavailable) { border-color: var(--acc-line); }
.package:has(:checked), .package.selected { border-color: var(--acc); background: var(--acc-soft); box-shadow: inset 3px 0 var(--acc); }
.package:has(:focus-visible) { outline: 2px solid var(--focus-color, var(--acc)); outline-offset: 2px; }
.package.unavailable { color: var(--ink-3); cursor: not-allowed; opacity: .65; }
.package input { width: 18px; height: 18px; margin: 0; flex: none; accent-color: var(--acc); }
.package-label { flex: 1 1 9ch; min-width: 0; font-weight: 600; }
.package-hint { font-size: var(--fs-12, 12px); font-weight: 400; }
.package-badge { padding: 2px 8px; border-radius: var(--r-full); background: var(--muted-surface); font-size: var(--fs-11, 11px); font-weight: 650; }
.recommended { color: var(--acc); background: var(--acc-soft); }
.price-unknown { color: var(--ink-2); font-size: var(--fs-12); font-weight: 650; white-space: normal; text-align: right; }
.package-unknown-note { align-items: flex-start; }
.package-unknown-note > svg { flex: none; margin-top: 2px; }

/* 摘要 */
.summary-sheet, .payment-sheet { padding: var(--step-pad); }
.summary-sheet { box-shadow: var(--sh-1), inset 0 3px var(--acc); }
.summary-lines { margin: 10px 0 0; }
.summary-lines > div, .summary-total { display: flex; justify-content: space-between; align-items: baseline; gap: 10px; padding: 9px 0; border-top: 1px solid var(--line); }
.summary-lines dt { color: var(--ink-3); flex: none; font-size: var(--fs-13); }
.summary-lines dd { min-width: 0; margin: 0; color: var(--ink-1); font-weight: 600; text-align: right; overflow-wrap: anywhere; }
.summary-total { align-items: center; margin-bottom: 12px; }
.summary-total > span { color: var(--ink-2); font-size: var(--fs-13); font-weight: 600; }
.summary-total strong { color: var(--ink-1); font-size: var(--fs-24, 24px); overflow-wrap: anywhere; text-align: right; }
.summary-total strong.price-unknown { font-size: var(--fs-14); color: var(--acc); }
.summary-sheet .notice { align-items: flex-start; overflow-wrap: anywhere; margin-bottom: 10px; }
.summary-sheet .notice > svg { flex: none; margin-top: 2px; }
.summary-sheet .pay-note { margin-top: 9px; }
.summary-sheet :deep(.btn-block) { min-height: 48px; font-size: var(--fs-14); }
.payment-sheet { display: grid; gap: 16px; max-width: 680px; overflow-wrap: anywhere; }
.footer-actions { display: flex; flex-wrap: wrap; gap: 8px; }
.payment-heading { scroll-margin-top: 120px; }

/* 候选区：三国分组卡片 */
.candidate-toolbar { display: flex; align-items: end; justify-content: space-between; flex-wrap: wrap; gap: 8px 12px; }
.candidate-title { display: grid; gap: 3px; min-width: 0; }
.candidate-title .faint { font-size: var(--fs-12, 12px); }
.candidate-toolbar :deep(.inp) { width: min(100%, 230px); background: var(--surface); }
.candidate-board {
  display: grid; gap: 14px; align-content: start;
  max-height: min(560px, 64dvh); overflow: auto; margin: 0; padding: 2px;
  border: 0; background: transparent;
  scrollbar-gutter: stable;
}
.candidate-group {
  border: 1px solid var(--line); border-radius: var(--r-lg);
  background: var(--surface); overflow: clip; box-shadow: var(--sh-1);
}
.candidate-group-head {
  position: sticky; top: 0; z-index: 1;
  display: flex; align-items: center; flex-wrap: wrap; gap: 5px 9px;
  padding: 10px 14px; background: var(--muted-surface); border-bottom: 1px solid var(--line);
  font-size: var(--fs-14);
}
.candidate-group-head strong { font-weight: 720; }
.candidate-group-head .faint { font-size: var(--fs-12); margin-left: auto; text-align: right; }
.candidate-row {
  display: grid; grid-template-columns: auto minmax(0, 1fr) auto auto auto;
  align-items: center; gap: 8px 12px; min-width: 0; min-height: 62px;
  padding: 11px 14px; border-top: 1px solid var(--line); cursor: pointer;
  transition: background var(--t), box-shadow var(--t);
}
.candidate-row:first-of-type { border-top: 0; }
.candidate-row:hover:not(.unavailable) { background: var(--acc-soft-2); }
.candidate-row.selected { background: var(--acc-soft); box-shadow: inset 4px 0 var(--acc); }
.candidate-row:has(:focus-visible) { outline: 2px solid var(--focus-color, var(--acc)); outline-offset: -2px; }
.candidate-row.unavailable { opacity: .55; cursor: not-allowed; }
.candidate-row input { width: 19px; height: 19px; margin: 0; accent-color: var(--acc); }
.candidate-main { display: grid; gap: 3px; min-width: 0; }
.candidate-main strong { font-size: var(--fs-15, 15px); line-height: 1.35; overflow-wrap: anywhere; }
.candidate-main .faint { font-size: var(--fs-12, 12px); line-height: var(--lh-snug); }
.candidate-price { font-size: var(--fs-14, 14px); font-weight: 720; white-space: nowrap; }
.candidate-price.price-unknown { max-width: 8.5em; white-space: normal; line-height: 1.35; }
.candidate-badge { padding: 3px 9px; border-radius: var(--r-full); color: var(--acc); background: var(--acc-soft); font-size: var(--fs-11, 11px); font-weight: 680; white-space: nowrap; }
.candidate-badge.muted { color: var(--ink-3); background: var(--muted-surface); }
.candidate-badge.picked { color: var(--on-acc); background: var(--acc); }
.candidate-empty { padding: 18px 14px; font-size: var(--fs-13); }
.candidate-group-error {
  display: flex; align-items: center; flex-wrap: wrap; gap: 8px 10px; padding: 12px 14px;
  color: var(--bad); background: var(--bad-soft); font-size: var(--fs-13); overflow-wrap: anywhere;
}
.candidate-group-error > svg { flex: none; }
.candidate-group-error > span { flex: 1 1 18ch; min-width: 0; }
.selected-strip {
  display: flex; flex-wrap: wrap; align-items: baseline; gap: 5px 10px;
  padding: 11px 13px; border: 1px solid var(--acc-line); border-left: 4px solid var(--acc);
  border-radius: var(--r-md); background: var(--acc-soft-2);
  overflow-wrap: anywhere;
}
.selected-strip .eyebrow { flex: none; }
.selected-strip .faint { font-size: var(--fs-12, 12px); }

/* CA/US/AU 多选与随机卡 */
.country-field { border: 0; padding: 0; margin: 0; min-inline-size: 0; }
.country-field legend { padding: 0; margin-bottom: 6px; float: left; width: 100%; }
.country-toggle { display: flex; flex-wrap: wrap; gap: 8px; clear: both; }
.country-chip {
  display: inline-flex; align-items: center; gap: 7px; min-height: 44px;
  padding: 8px 13px; border: 1px solid var(--control-line); border-radius: var(--r-full);
  background: var(--surface); color: var(--ink-2); font-size: var(--fs-13); font-weight: 620;
  cursor: pointer; transition: border-color var(--t), background var(--t), color var(--t), box-shadow var(--t);
}
.country-chip:hover { border-color: var(--acc); }
.country-chip.active { border-color: var(--acc); background: var(--acc-soft); color: var(--acc); box-shadow: inset 0 0 0 1px var(--acc); }
.country-chip:has(:focus-visible) { outline: 2px solid var(--focus-color, var(--acc)); outline-offset: 2px; }
.country-chip:has(:disabled) { cursor: not-allowed; opacity: .72; }
.country-chip input { width: 17px; height: 17px; margin: 0; accent-color: var(--acc); flex: none; }
.country-code { font-size: var(--fs-11); letter-spacing: .06em; }
.country-mode {
  padding: 1px 7px; border-radius: var(--r-full); background: var(--muted-surface);
  color: var(--ink-2); font-size: var(--fs-11); font-weight: 650; white-space: nowrap;
}
.country-chip.active .country-mode { background: var(--surface); color: var(--acc); }
.candidate-row.random-card { background: color-mix(in srgb, var(--acc) 4%, var(--surface)); }
.candidate-row.random-card:hover:not(.unavailable) { background: var(--acc-soft-2); }
.candidate-row.random-card.selected { background: var(--acc-soft); }
.random-title { display: inline-flex; align-items: center; gap: 7px; color: var(--acc); letter-spacing: .01em; }
.random-title > svg { flex: none; }
.country-hint { margin-top: 6px; font-size: var(--fs-12); }
.country-badge {
  padding: 3px 8px; border-radius: var(--r-full); color: var(--acc); background: var(--acc-soft);
  font-size: var(--fs-11); font-weight: 720; letter-spacing: .05em; white-space: nowrap;
}
.partial-note { align-items: center; }
.partial-note > span { flex: 1 1 22ch; min-width: 0; }
@container (max-width: 850px) {
  .source-form { grid-template-columns: minmax(0, 1fr) auto; }
  .account-field { grid-column: 1 / -1; }
  .country-field { min-width: 0; }
}
@container (max-width: 640px) {
  .purchase { gap: 14px; }
  .purchase-columns { grid-template-columns: minmax(0, 1fr); gap: 14px; }
  .source-form { grid-template-columns: minmax(0, 1fr); }
  .fetch-action { margin-top: 0; width: 100%; min-height: 48px; }
  .purchase-progress li { padding: 9px 8px; font-size: var(--fs-12); }
  .summary-sheet { position: static; }
  .candidate-toolbar { flex-direction: column; align-items: stretch; }
  .candidate-toolbar :deep(.inp) { width: 100%; min-height: 44px; }
  .candidate-board { max-height: min(540px, 62dvh); gap: 12px; }
  .candidate-group-head { padding: 9px 12px; }
  .candidate-group-head .faint { margin-left: 0; text-align: left; flex-basis: 100%; }
  .candidate-row {
    grid-template-columns: auto minmax(0, 1fr) auto;
    grid-template-areas: 'radio main price' 'radio badge badge';
    gap: 6px 10px; min-height: 64px; padding: 12px;
  }
  .candidate-row > input { grid-area: radio; align-self: start; margin-top: 2px; }
  .candidate-main { grid-area: main; }
  .candidate-main strong { font-size: var(--fs-13); text-wrap: balance; }
  .candidate-row > .country-badge { display: none; }
  .candidate-price { grid-area: price; align-self: start; padding-top: 1px; }
  .candidate-price.price-unknown { max-width: 5.2em; font-size: var(--fs-11); }
  .candidate-badge { grid-area: badge; justify-self: start; }
  .country-toggle { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 7px; }
  .country-chip { justify-content: center; flex-wrap: nowrap; gap: 4px; padding: 8px 4px; border-radius: var(--r-lg); font-size: var(--fs-12); text-align: center; white-space: nowrap; }
  .country-chip input { width: 16px; height: 16px; }
  .country-chip .country-mode { display: none; }
  .package { min-height: 52px; padding: 10px 12px; }
  .summary-total strong { font-size: var(--fs-21); }
  .summary-total strong.price-unknown { font-size: var(--fs-14); }
}
@container (min-width: 641px) {
  .summary-sheet { position: sticky; top: 18px; }
}
@media (pointer: coarse) {
  .purchase :is(.btn, select) { min-height: 44px; }
  .candidate-row, .package, .country-chip { min-height: 48px; }
}
</style>

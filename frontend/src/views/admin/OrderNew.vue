<template>
  <div class="order">
    <div class="left">
      <section class="card step">
        <header class="step-head">
          <span class="step-no mono">1</span>
          <div class="step-titles">
            <h2>选择账号</h2>
            <p>从账号池挑一个活跃账号，用来拉取可购买的号码</p>
          </div>
          <span v-if="accountId" class="chip chip-brand mono">#{{ accountId }}</span>
        </header>

        <div v-if="loadingAccounts && accounts.length === 0" class="acc-grid" aria-busy="true">
          <div v-for="i in 3" :key="i" class="sk" style="height: 56px" />
        </div>

        <EmptyState
          v-else-if="accounts.length === 0"
          icon="users"
          title="还没有可用账号"
          hint="先去账号池注册或手动添加一个账号，再回来选号下单。"
        >
          <template #action>
            <RouterLink to="/admin/accounts" class="btn btn-primary btn-sm">去账号池</RouterLink>
          </template>
        </EmptyState>

        <div v-else class="acc-grid">
          <button
            v-for="a in accounts"
            :key="a.id"
            type="button"
            class="acc-chip"
            :class="{ active: accountId === a.id }"
            :disabled="a.status !== 'active'"
            :aria-pressed="accountId === a.id"
            @click="pickAccount(a.id)"
          >
            <span class="avatar" aria-hidden="true">{{ a.email.slice(0, 1).toUpperCase() }}</span>
            <span class="acc-txt">
              <span class="acc-email mono">{{ a.email }}</span>
              <span class="acc-sub faint">
                #{{ a.id }} · {{ statusMeta(a.status).label }}
                <template v-if="a.balance !== null"> · 余额 {{ a.balance }}</template>
              </span>
            </span>
            <StatusTag :status="a.status" />
          </button>
        </div>

        <div class="step-foot">
          <div class="country">
            <span class="field-label">国家</span>
            <AppInput v-model="country" mono size="sm" aria-label="国家代码" class="country-input" />
          </div>
          <div class="step-actions">
            <AppButton
              size="sm"
              variant="primary"
              :loading="loadingNumbers"
              :disabled="!accountId"
              @click="loadNumbers"
            >
              <template #icon><Icon name="refresh" :size="14" /></template>
              {{ candidates.length ? '换一批号码' : '拉取号码' }}
            </AppButton>
            <span v-if="fetchedAt" class="faint batch">本批 {{ shortTime(fetchedAt) }}</span>
          </div>
        </div>
      </section>

      <section class="card step">
        <header class="step-head">
          <span class="step-no mono">2</span>
          <div class="step-titles">
            <h2>选号码 + 套餐</h2>
            <p>带「推荐」的套餐默认选中，已买过的套餐不可重复购买</p>
          </div>
        </header>

        <div v-if="!accountId" class="placeholder">
          <EmptyState
            icon="phone"
            title="先选一个账号"
            hint="选好账号后点「拉取号码」，这里会出现可购买的号码与套餐。"
          />
        </div>

        <div v-else-if="loadingNumbers" class="num-grid" aria-busy="true">
          <div v-for="i in 6" :key="i" class="cand">
            <div class="sk" style="height: 18px; width: 60%" />
            <div class="sk" style="height: 32px; width: 100%; margin-top: 12px" />
            <div class="sk" style="height: 32px; width: 100%; margin-top: 6px" />
          </div>
        </div>

        <EmptyState
          v-else-if="candidates.length === 0"
          icon="search"
          title="还没有拉到号码"
          hint="点上面的「拉取号码」。如果一直为空，可以换个国家代码再试。"
        />

        <div v-else class="num-grid">
          <article
            v-for="c in candidates"
            :key="c.phone_number"
            class="cand"
            :class="{ active: selected === c.phone_number }"
          >
            <header class="cand-head">
              <span class="cand-phone mono">{{ c.phone_display }}</span>
              <span class="cand-price mono">${{ c.buy_price }}</span>
            </header>
            <div class="pkg-list">
              <label
                v-for="p in c.packages"
                :key="p.id"
                class="pkg"
                :class="{ disabled: p.already_bought, active: pkgMap[c.phone_number] === p.id }"
              >
                <input
                  type="radio"
                  class="sr-only"
                  :name="`pkg_${c.phone_number}`"
                  :value="p.id"
                  :disabled="p.already_bought"
                  :checked="pkgMap[c.phone_number] === p.id"
                  @change="setPkg(c.phone_number, p.id)"
                />
                <span class="radio" aria-hidden="true" />
                <span class="pkg-name">{{ p.label }}</span>
                <span class="pkg-price mono">${{ p.buy_price }}</span>
                <span v-if="p.recommended" class="badge brand">推荐</span>
                <span v-if="p.already_bought" class="badge mute">已买过</span>
              </label>
            </div>
          </article>
        </div>
      </section>
    </div>

    <aside class="pay-col">
      <section class="card pay">
        <template v-if="!order">
          <header class="pay-head">
            <h2>订单摘要</h2>
            <span class="pill mute">待下单</span>
          </header>

          <dl class="summary">
            <div>
              <dt>账号</dt>
              <dd class="mono">{{ accountLabel }}</dd>
            </div>
            <div>
              <dt>号码</dt>
              <dd class="mono">{{ selectedCandidate?.phone_display ?? '未选择' }}</dd>
            </div>
            <div>
              <dt>套餐</dt>
              <dd>{{ selectedPkg?.label ?? '未选择' }}</dd>
            </div>
            <div>
              <dt>国家</dt>
              <dd class="mono">{{ country || '--' }}</dd>
            </div>
          </dl>

          <div class="amount-row">
            <span class="amount-label">应付</span>
            <strong class="mono amount">{{
              selectedPkg ? `$${selectedPkg.buy_price}` : '--'
            }}</strong>
          </div>

          <AppButton
            block
            variant="primary"
            size="lg"
            :loading="ordering"
            :disabled="!canOrder"
            @click="submit"
          >
            <template #icon><Icon name="wallet" :size="16" /></template>
            下单并生成支付链接
          </AppButton>

          <p class="hint">下单后会生成支付宝支付链接，请在倒计时结束前完成支付。</p>

          <div v-if="error" class="notice bad" role="alert">
            <Icon name="alert" :size="15" />
            <span>{{ error }}</span>
          </div>
        </template>

        <template v-else>
          <header class="pay-head">
            <h2 class="mono">{{ order.phone_display }}</h2>
            <StatusTag :status="order.status" />
          </header>
          <p class="order-no faint">
            订单号 <span class="mono">{{ order.order_no }}</span>
          </p>

          <div class="ring-wrap">
            <CountdownRing :to="order.expire_at" :size="132" :stroke="7" />
          </div>

          <div class="amount-block">
            <span class="amount-label">渠道金额</span>
            <strong class="mono amount big">
              {{ formatAmount(order.channel_amount, order.channel_currency) }}
            </strong>
            <span class="faint">订单金额 {{ formatAmount(order.paid_amount, order.currency) }}</span>
          </div>

          <div class="pay-actions">
            <a
              class="btn btn-primary btn-lg btn-block"
              :href="order.pay_url"
              target="_blank"
              rel="noopener"
            >
              <Icon name="wallet" :size="16" />
              打开支付宝付款
            </a>
            <div class="row">
              <div class="flex-1">
                <CopyButton :text="order.pay_url" label="复制链接" variant="outline" block />
              </div>
              <AppButton variant="outline" :loading="checking" @click="check">
                <template #icon><Icon name="checkCircle" :size="15" /></template>
                已完成支付
              </AppButton>
            </div>
          </div>

          <div v-if="checkResult" class="notice" :class="checkTone" role="status">
            <Icon :name="checkTone === 'ok' ? 'checkCircle' : 'info'" :size="15" />
            <span>{{ checkResult }}</span>
          </div>

          <RouterLink
            v-if="checkResult && checkTone === 'ok'"
            to="/admin/numbers"
            class="btn btn-outline btn-sm btn-block"
          >
            去「我的号码」查看
          </RouterLink>

          <AppButton block variant="ghost" @click="resetOrder">
            <template #icon><Icon name="arrowLeft" :size="14" /></template>
            重新选号
          </AppButton>
        </template>
      </section>
    </aside>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { useMessage } from 'naive-ui'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import CopyButton from '@/components/CopyButton.vue'
import CountdownRing from '@/components/CountdownRing.vue'
import EmptyState from '@/components/EmptyState.vue'
import Icon from '@/components/Icon.vue'
import StatusTag from '@/components/StatusTag.vue'
import { apiGet, apiPost, ApiError } from '@/api/client'
import type {
  Account,
  AvailableNumbers,
  Candidate,
  OrderCheckResult,
  OrderCreated,
  Paged,
  Pkg,
} from '@/api/types'
import { statusMeta } from '@/utils/labels'
import { formatAmount } from '@/utils/format'
import { shortTime } from '@/utils/time'

const message = useMessage()

const accounts = ref<Account[]>([])
const loadingAccounts = ref(false)
const accountId = ref<number | null>(null)
const country = ref('CA')
const candidates = ref<Candidate[]>([])
const selected = ref<string | null>(null)
const pkgMap = ref<Record<string, string>>({})
const fetchedAt = ref<string | null>(null)
const loadingNumbers = ref(false)
const ordering = ref(false)
const order = ref<OrderCreated | null>(null)
const checking = ref(false)
const checkResult = ref('')
const checkTone = ref<'ok' | 'warn' | 'bad'>('warn')
const error = ref('')

const selectedCandidate = computed<Candidate | null>(
  () => candidates.value.find((c) => c.phone_number === selected.value) ?? null,
)

const selectedPkg = computed<Pkg | null>(() => {
  const c = selectedCandidate.value
  if (!c || !selected.value) return null
  const id = pkgMap.value[selected.value]
  return c.packages.find((p) => p.id === id) ?? null
})

const accountLabel = computed(() => {
  const a = accounts.value.find((x) => x.id === accountId.value)
  return a ? `#${a.id} ${a.email}` : '未选择'
})

const canOrder = computed(
  () => !!accountId.value && !!selected.value && !!selectedPkg.value && !ordering.value,
)

async function loadAccounts() {
  loadingAccounts.value = true
  try {
    const data = await apiGet<Paged<Account>>('/admin/accounts', { page: 1, size: 100 })
    accounts.value = data.items
    const firstActive = data.items.find((a) => a.status === 'active')
    if (!accountId.value && firstActive) accountId.value = firstActive.id
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '加载账号失败')
  } finally {
    loadingAccounts.value = false
  }
}

function pickAccount(id: number) {
  if (accountId.value === id) return
  accountId.value = id
  candidates.value = []
  selected.value = null
  pkgMap.value = {}
  fetchedAt.value = null
  order.value = null
  error.value = ''
  checkResult.value = ''
}

function setPkg(phone: string, pkgId: string) {
  pkgMap.value = { ...pkgMap.value, [phone]: pkgId }
  selected.value = phone
  error.value = ''
}

function autoPick(c: Candidate) {
  const pick =
    c.packages.find((p) => p.recommended && !p.already_bought) ??
    c.packages.find((p) => !p.already_bought)
  if (pick) pkgMap.value = { ...pkgMap.value, [c.phone_number]: pick.id }
}

async function loadNumbers() {
  if (!accountId.value || loadingNumbers.value) return
  // 已有号码时视为「换一批」：带上 nocache 让上游重新拉取
  const force = candidates.value.length > 0
  loadingNumbers.value = true
  error.value = ''
  order.value = null
  checkResult.value = ''
  try {
    const data = await apiGet<AvailableNumbers>(
      `/admin/accounts/${accountId.value}/available-numbers`,
      { country: country.value.trim() || 'CA', limit: 30, nocache: force ? 1 : undefined },
    )
    candidates.value = data.items
    fetchedAt.value = data.fetched_at
    pkgMap.value = {}
    selected.value = null
    const first = data.items[0]
    if (first) {
      selected.value = first.phone_number
      autoPick(first)
    }
  } catch (err) {
    candidates.value = []
    message.error(err instanceof ApiError ? err.message : '拉取号码失败')
  } finally {
    loadingNumbers.value = false
  }
}

async function submit() {
  if (!canOrder.value || !accountId.value || !selected.value || !selectedPkg.value) return
  ordering.value = true
  error.value = ''
  checkResult.value = ''
  try {
    order.value = await apiPost<OrderCreated>('/admin/orders', {
      account_id: accountId.value,
      phone_number: selected.value,
      country: country.value.trim() || 'CA',
      package_id: selectedPkg.value.id,
      pay_method_id: 2,
    })
    message.success('下单成功，去支付吧')
  } catch (err) {
    error.value = err instanceof ApiError ? `${err.message}（${err.code}）` : '下单失败'
    message.error(error.value)
  } finally {
    ordering.value = false
  }
}

async function check() {
  if (!order.value || checking.value) return
  checking.value = true
  try {
    const data = await apiPost<OrderCheckResult>(`/admin/orders/${order.value.order_no}/check`)
    if (data.status === 'paid') {
      checkTone.value = 'ok'
      checkResult.value = '支付成功，号码已进入「我的号码」。'
      message.success('支付成功')
    } else if (data.status === 'pending') {
      checkTone.value = 'warn'
      checkResult.value = '渠道处理中，稍后再点一次「已完成支付」。'
    } else {
      checkTone.value = 'bad'
      checkResult.value = data.message || `当前状态：${statusMeta(data.status).label}`
    }
  } catch (err) {
    checkTone.value = 'bad'
    checkResult.value = err instanceof ApiError ? err.message : '查询失败'
  } finally {
    checking.value = false
  }
}

function resetOrder() {
  order.value = null
  checkResult.value = ''
  error.value = ''
}

onMounted(loadAccounts)
</script>

<style scoped>
.order {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: var(--sp-4);
  align-items: start;
}

@media (min-width: 1100px) {
  .order {
    grid-template-columns: minmax(0, 1fr) 336px;
  }

  .pay-col {
    position: sticky;
    top: 20px;
  }
}

.left {
  display: flex;
  flex-direction: column;
  gap: var(--sp-4);
  min-width: 0;
}

/* ---------- step shell ---------- */

.step {
  padding: var(--sp-4);
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
}

.step-head {
  display: flex;
  align-items: flex-start;
  gap: var(--sp-3);
}

.step-no {
  width: 24px;
  height: 24px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: var(--r-xs);
  background: var(--acc-soft);
  border: 1px solid var(--acc-line);
  color: var(--acc);
  font-size: var(--fs-11);
  font-weight: var(--fw-bold);
  margin-top: 1px;
}

.step-titles {
  flex: 1;
  min-width: 0;
}

.step-titles h2 {
  font-size: var(--fs-14);
  font-weight: var(--fw-bold);
  letter-spacing: var(--ls-tight);
  color: var(--ink-1);
}

.step-titles p {
  margin-top: 2px;
  font-size: var(--fs-11);
  color: var(--ink-3);
}

/* ---------- account rail ---------- */

.acc-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(238px, 1fr));
  gap: var(--sp-2);
  max-height: 230px;
  overflow-y: auto;
  padding-right: 2px;
}

.acc-chip {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  padding: 9px 11px;
  border-radius: var(--r-sm);
  border: 1px solid var(--line);
  background: var(--glass-bg-2);
  color: var(--ink-1);
  font-family: inherit;
  text-align: left;
  cursor: pointer;
  min-width: 0;
  transition:
    border-color var(--t),
    background var(--t),
    box-shadow var(--t);
}

.acc-chip:hover:not(:disabled) {
  border-color: var(--line-strong);
  background: var(--glass-bg-3);
}

.acc-chip.active {
  border-color: var(--acc-line);
  background: var(--acc-soft-2);
  box-shadow: var(--sh-glow);
}

.acc-chip:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.avatar {
  width: 26px;
  height: 26px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: var(--acc-soft);
  border: 1px solid var(--acc-line);
  color: var(--acc);
  font-family: var(--font-mono);
  font-size: var(--fs-11);
  font-weight: var(--fw-bold);
}

.acc-txt {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
  flex: 1;
  line-height: 1.4;
}

.acc-email {
  font-size: var(--fs-12);
  font-weight: var(--fw-semibold);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.acc-sub {
  font-size: var(--fs-10);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.step-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-3);
  flex-wrap: wrap;
  padding-top: var(--sp-3);
  border-top: 1px solid var(--line);
}

.country {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
}

.country-input {
  width: 76px;
}

.step-actions {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
}

.batch {
  font-size: var(--fs-11);
}

/* ---------- number grid ---------- */

.num-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(232px, 1fr));
  gap: var(--sp-2);
}

.cand {
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  background: var(--glass-bg-2);
  padding: var(--sp-3);
  transition:
    border-color var(--t),
    background var(--t),
    box-shadow var(--t);
}

.cand:hover {
  border-color: var(--line-strong);
}

.cand.active {
  border-color: var(--acc-line);
  background: var(--acc-soft-2);
  box-shadow: var(--sh-glow);
}

.cand-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--sp-2);
  margin-bottom: var(--sp-2);
}

.cand-phone {
  font-size: var(--fs-14);
  font-weight: var(--fw-bold);
  letter-spacing: 0.01em;
  color: var(--ink-1);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.cand-price {
  font-size: var(--fs-11);
  color: var(--ink-3);
  flex: none;
}

.pkg-list {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.pkg {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  padding: 7px 9px;
  border-radius: var(--r-xs);
  border: 1px solid var(--line);
  background: var(--glass-bg-2);
  cursor: pointer;
  font-size: var(--fs-11);
  transition:
    border-color var(--t),
    background var(--t);
}

.pkg:hover:not(.disabled) {
  border-color: var(--line-strong);
}

.pkg:focus-within {
  outline: 2px solid var(--acc-1);
  outline-offset: 1px;
}

.pkg.active {
  border-color: var(--acc-line);
  background: var(--acc-soft);
}

.pkg.disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.radio {
  width: 13px;
  height: 13px;
  flex: none;
  border-radius: 50%;
  border: 1.5px solid var(--line-strong);
  position: relative;
  transition: border-color var(--t);
}

.pkg.active .radio {
  border-color: var(--acc-1);
}

.pkg.active .radio::after {
  content: '';
  position: absolute;
  inset: 2px;
  border-radius: 50%;
  background: var(--acc-1);
}

.pkg-name {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: var(--ink-2);
}

.pkg.active .pkg-name {
  color: var(--ink-1);
  font-weight: var(--fw-semibold);
}

.pkg-price {
  color: var(--ink-2);
  font-size: var(--fs-11);
  flex: none;
}

.badge {
  flex: none;
  font-size: var(--fs-10);
  font-weight: var(--fw-bold);
  letter-spacing: var(--ls-wide);
  padding: 2px 5px;
  border-radius: var(--r-xs);
}

.badge.brand {
  background: var(--acc-soft);
  border: 1px solid var(--acc-line);
  color: var(--acc);
}

.badge.mute {
  background: var(--mute-soft);
  color: var(--ink-3);
}

.placeholder {
  padding: 4px 0;
}

/* ---------- pay panel ---------- */

.pay {
  padding: var(--sp-4);
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
}

.pay-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-2);
}

.pay-head h2 {
  font-size: var(--fs-14);
  font-weight: var(--fw-bold);
  letter-spacing: var(--ls-tight);
  color: var(--ink-1);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.summary {
  display: flex;
  flex-direction: column;
  gap: 9px;
  margin: 0;
}

.summary > div {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--sp-3);
}

.summary dt {
  font-size: var(--fs-11);
  color: var(--ink-3);
  flex: none;
}

.summary dd {
  margin: 0;
  font-size: var(--fs-12);
  color: var(--ink-2);
  text-align: right;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.amount-row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--sp-3);
  padding: 11px 0;
  border-top: 1px solid var(--line);
  border-bottom: 1px solid var(--line);
}

.amount-label {
  font-size: var(--fs-11);
  color: var(--ink-3);
  letter-spacing: 0.02em;
}

.amount {
  font-size: var(--fs-26);
  font-weight: var(--fw-bold);
  letter-spacing: var(--ls-tight);
  line-height: 1.1;
  color: var(--ink-1);
}

.amount.big {
  font-size: var(--fs-34);
}

.hint {
  font-size: var(--fs-11);
  line-height: var(--lh-base);
  color: var(--ink-3);
}

.order-no {
  font-size: var(--fs-11);
  margin-top: -6px;
}

.order-no .mono {
  color: var(--ink-2);
}

.ring-wrap {
  display: flex;
  justify-content: center;
  padding: 4px 0 2px;
}

.amount-block {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2px;
  text-align: center;
}

.amount-block .faint {
  font-size: var(--fs-11);
}

.pay-actions {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
}

.flex-1 {
  flex: 1;
  min-width: 0;
}
</style>

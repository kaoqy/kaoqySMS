<template>
  <AppModal
    :model-value="modelValue"
    :title="step === 'pay' ? '完成续费支付' : step === 'done' ? '续费成功' : '续费号码'"
    :subtitle="
      step === 'pick'
        ? '选择套餐，生成支付宝支付链接后完成付款'
        : step === 'pay'
          ? '支付完成后回到这里点「已完成支付」'
          : '到期时间已延长，号码继续生效'
    "
    @update:model-value="(v: boolean) => emit('update:modelValue', v)"
  >
    <!-- 号码：等宽大号 -->
    <div class="num-plate">
      <span class="cap">号码</span>
      <strong class="mono">{{ options?.phone_number || phoneDisplay || '—' }}</strong>
      <span v-if="countryCode" class="chip mono">{{ countryCode }}</span>
    </div>

    <!-- ① 选套餐 -->
    <template v-if="step === 'pick'">
      <div v-if="loading" class="stack" aria-busy="true" aria-label="加载续费套餐">
        <div v-for="i in 3" :key="i" class="sk" style="height: 58px" />
      </div>

      <EmptyState
        v-else-if="packages.length === 0"
        icon="ticket"
        title="没有可用套餐"
        hint="上游暂未返回可续费套餐，稍后再试或到「选号下单」页面查看。"
      />

      <div v-else class="pkgs" role="radiogroup" aria-label="续费套餐">
        <button
          v-for="p in packages"
          :key="p.id"
          type="button"
          role="radio"
          class="pkg"
          :class="{ on: selected === p.id }"
          :aria-checked="selected === p.id ? 'true' : 'false'"
          @click="selected = p.id"
        >
          <span class="radio" aria-hidden="true" />
          <span class="pkg-main">
            <span class="pkg-label">{{ p.label }}</span>
            <span class="pkg-meta mono">{{ durationText(p) }}</span>
          </span>
          <span class="pkg-right">
            <span v-if="p.recommended" class="pill brand">推荐</span>
            <span class="price mono">${{ p.buy_price }}</span>
          </span>
        </button>
      </div>

      <p v-if="error" class="notice bad">{{ error }}</p>
    </template>

    <!-- ② 支付 -->
    <template v-else-if="step === 'pay' && order">
      <div class="pay-grid">
        <div class="amount">
          <span class="cap">应付金额</span>
          <strong class="mono">
            {{ orderAmount ?? '—' }}
            <span class="cur">{{ order.channel_currency || order.currency }}</span>
          </strong>
          <span class="faint mono order-no">{{ order.order_no }}</span>
        </div>
        <CountdownRing :to="order.expire_at" :size="112" :stroke="7" />
      </div>

      <div class="pay-actions">
        <AppButton variant="outline" size="sm" @click="copyLink">
          <template #icon><Icon name="copy" :size="14" /></template>
          {{ copied ? '已复制' : '复制链接' }}
        </AppButton>
        <AppButton variant="outline" size="sm" :disabled="!order.pay_url" @click="openPay">
          <template #icon><Icon name="external" :size="14" /></template>
          打开支付宝付款
        </AppButton>
      </div>

      <p v-if="payHint" class="notice" :class="payHintTone">{{ payHint }}</p>
    </template>

    <!-- ③ 成功 -->
    <div v-else-if="step === 'done'" class="done">
      <span class="done-ico" aria-hidden="true"><Icon name="checkCircle" :size="26" /></span>
      <p class="done-title">支付已确认，号码已续费</p>
      <p class="faint">到期时间已延长，列表会立即刷新。</p>
    </div>

    <template #footer>
      <template v-if="step === 'pick'">
        <AppButton variant="ghost" size="sm" @click="emit('update:modelValue', false)">取消</AppButton>
        <AppButton
          variant="primary"
          size="sm"
          :loading="submitting"
          :disabled="!selected || loading"
          @click="createOrder"
        >
          生成续费支付链接
        </AppButton>
      </template>

      <template v-else-if="step === 'pay'">
        <AppButton variant="ghost" size="sm" @click="emit('update:modelValue', false)">关闭</AppButton>
        <AppButton variant="primary" size="sm" :loading="checking" @click="checkPaid">
          {{ checking ? '查询中' : '已完成支付' }}
        </AppButton>
      </template>

      <template v-else>
        <AppButton variant="primary" size="sm" @click="emit('update:modelValue', false)">完成</AppButton>
      </template>
    </template>
  </AppModal>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useMessage } from 'naive-ui'
import AppModal from './AppModal.vue'
import AppButton from './AppButton.vue'
import CountdownRing from './CountdownRing.vue'
import EmptyState from './EmptyState.vue'
import Icon from './Icon.vue'
import { apiGet, apiPost } from '@/api/client'
import type { OrderCheckResult, OrderCreated, Pkg, RenewOptions } from '@/api/types'
import { copyText } from '@/utils/clipboard'

const props = withDefaults(
  defineProps<{
    modelValue: boolean
    numberId: number | null
    phoneDisplay?: string
    countryCode?: string
  }>(),
  { phoneDisplay: '', countryCode: '' },
)

const emit = defineEmits<{
  (e: 'update:modelValue', v: boolean): void
  (e: 'paid'): void
}>()

const message = useMessage()

type Step = 'pick' | 'pay' | 'done'

const step = ref<Step>('pick')
const loading = ref(false)
const submitting = ref(false)
const checking = ref(false)
const error = ref('')
const payHint = ref('')
const payHintTone = ref<'ok' | 'warn' | 'bad' | 'info'>('info')
const copied = ref(false)

const options = ref<RenewOptions | null>(null)
const selected = ref('')
const order = ref<OrderCreated | null>(null)

const packages = computed<Pkg[]>(() => options.value?.packages ?? [])

/** 渠道金额优先；续费接口可能用 amount 而非 paid_amount，逐级兜底 */
const orderAmount = computed<number | null>(() => {
  const o = order.value
  if (!o) return null
  return o.channel_amount ?? o.amount ?? o.paid_amount ?? null
})

function durationText(p: Pkg): string {
  if (p.duration_type === null || p.duration_value === null) return '有效期以套餐说明为准'
  const unit = p.duration_type === 1 ? '天' : p.duration_type === 2 ? '月' : '单位'
  return `${p.duration_value} ${unit}`
}

function reset() {
  step.value = 'pick'
  loading.value = false
  submitting.value = false
  checking.value = false
  error.value = ''
  payHint.value = ''
  copied.value = false
  options.value = null
  selected.value = ''
  order.value = null
}

async function load() {
  const id = props.numberId
  if (id === null) return
  loading.value = true
  error.value = ''
  try {
    const data = await apiGet<RenewOptions>(`/admin/numbers/${id}/renew-options`)
    options.value = data
    const preferred = data.packages.find((p) => p.recommended) ?? data.packages[0]
    selected.value = preferred ? preferred.id : ''
  } catch (err) {
    error.value = err instanceof Error ? err.message : '套餐加载失败'
  } finally {
    loading.value = false
  }
}

watch(
  () => [props.modelValue, props.numberId] as const,
  ([open]) => {
    if (open) {
      reset()
      void load()
    } else {
      reset()
    }
  },
  { immediate: true },
)

async function createOrder() {
  const id = props.numberId
  if (id === null || !selected.value) return
  submitting.value = true
  error.value = ''
  try {
    const created = await apiPost<OrderCreated>(`/admin/numbers/${id}/renew`, {
      package_id: selected.value,
    })
    order.value = created
    step.value = 'pay'
    payHint.value = ''
  } catch (err) {
    error.value = err instanceof Error ? err.message : '生成支付链接失败'
    message.error(error.value)
  } finally {
    submitting.value = false
  }
}

async function copyLink() {
  if (!order.value?.pay_url) {
    message.warning('上游没有返回支付链接')
    return
  }
  const ok = await copyText(order.value.pay_url)
  copied.value = ok
  if (ok) {
    message.success('支付链接已复制')
    window.setTimeout(() => {
      copied.value = false
    }, 1400)
  }
}

function openPay() {
  if (!order.value?.pay_url) return
  window.open(order.value.pay_url, '_blank', 'noopener,noreferrer')
}

async function checkPaid() {
  if (!order.value) return
  checking.value = true
  try {
    const res = await apiPost<OrderCheckResult>(`/admin/orders/${order.value.order_no}/check`)
    if (res.status === 'paid') {
      step.value = 'done'
      payHintTone.value = 'ok'
      payHint.value = '支付成功'
      message.success('续费成功，号码到期时间已延长')
      emit('paid')
    } else if (res.status === 'pending') {
      payHintTone.value = 'warn'
      payHint.value = res.message || '上游还没收到支付结果，稍等几秒再点一次「已完成支付」。'
      message.warning('尚未支付完成，请稍后再试')
    } else {
      payHintTone.value = 'bad'
      payHint.value = res.message || (res.status === 'expired' ? '支付链接已过期' : '支付失败')
      message.error(payHint.value)
    }
  } catch (err) {
    payHintTone.value = 'bad'
    payHint.value = err instanceof Error ? err.message : '查询支付状态失败'
    message.error(payHint.value)
  } finally {
    checking.value = false
  }
}
</script>

<style scoped>
.num-plate {
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  padding: 12px 14px;
  border-radius: var(--r-md);
  border: 1px solid var(--line);
  background: var(--glass-bg-2);
}

.cap {
  font-size: var(--fs-10);
  font-weight: var(--fw-semibold);
  letter-spacing: var(--ls-caps);
  text-transform: uppercase;
  color: var(--ink-3);
}

.num-plate strong {
  font-size: var(--fs-21);
  font-weight: var(--fw-bold);
  letter-spacing: 0.02em;
  color: var(--ink-1);
  line-height: 1.1;
}

.pkgs {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
}

.pkg {
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  padding: 12px 14px;
  border-radius: var(--r-md);
  border: 1px solid var(--line);
  background: var(--glass-bg-2);
  color: var(--ink-1);
  font-family: inherit;
  text-align: left;
  cursor: pointer;
  transition:
    border-color var(--t),
    background var(--t),
    box-shadow var(--t);
}

.pkg:hover {
  border-color: var(--line-strong);
}

.pkg.on {
  border-color: var(--acc-line);
  background: var(--acc-soft-2);
  box-shadow: var(--sh-glow);
}

.radio {
  width: 15px;
  height: 15px;
  flex: none;
  border-radius: 50%;
  border: 1px solid var(--line-strong);
  transition:
    border-color var(--t),
    box-shadow var(--t);
}

.pkg.on .radio {
  border-color: var(--acc-1);
  box-shadow: inset 0 0 0 3.5px var(--acc-1);
}

.pkg-main {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
  flex: 1;
}

.pkg-label {
  font-size: var(--fs-13);
  font-weight: var(--fw-semibold);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pkg-meta {
  font-size: var(--fs-11);
  color: var(--ink-3);
}

.pkg-right {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  flex: none;
}

.price {
  font-size: var(--fs-14);
  font-weight: var(--fw-bold);
  color: var(--ink-1);
}

.pay-grid {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-4);
  padding: 14px;
  border-radius: var(--r-md);
  border: 1px solid var(--acc-line);
  background: var(--acc-soft-2);
}

.amount {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}

.amount strong {
  font-size: var(--fs-34);
  font-weight: var(--fw-bold);
  letter-spacing: var(--ls-tight);
  line-height: 1.05;
  color: var(--ink-1);
}

.cur {
  font-size: var(--fs-13);
  font-weight: var(--fw-semibold);
  color: var(--ink-2);
  letter-spacing: 0;
}

.order-no {
  font-size: var(--fs-11);
  letter-spacing: 0.02em;
}

.pay-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sp-2);
}

.done {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: var(--sp-5) 0;
  text-align: center;
}

.done-ico {
  display: grid;
  place-items: center;
  width: 52px;
  height: 52px;
  border-radius: 50%;
  background: var(--ok-soft);
  color: var(--ok);
  border: 1px solid color-mix(in srgb, var(--ok) 30%, transparent);
  margin-bottom: 4px;
}

.done-title {
  font-size: var(--fs-14);
  font-weight: var(--fw-bold);
  color: var(--ink-1);
}
</style>

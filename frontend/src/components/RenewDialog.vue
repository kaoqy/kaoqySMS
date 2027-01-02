<template>
  <AppModal
    :model-value="modelValue"
    :title="step === 'pay' ? '完成续费付款' : step === 'done' ? '续费成功' : '续费号码'"
    :subtitle="isDial
      ? (step === 'done' ? '认领时长已延长，不超过真实到期。' : 'Dial 续费只延长平台认领时长，不超过号码真实到期，无需付款。')
      : step === 'pay' ? '付款后回到此处确认订单状态。' : step === 'done' ? '支付已确认，号码的有效期已延长。' : '选好套餐后生成续费订单。'"
    :close-on-backdrop="!submitting && !checking"
    @update:model-value="setOpen"
  >
    <ol class="renew-steps" aria-label="续费步骤" role="list">
      <li v-for="entry in stages" :key="entry.key" :aria-current="step === entry.key ? 'step' : undefined">
        <span class="mono" aria-hidden="true">{{ entry.index }}</span> {{ entry.label }}
      </li>
    </ol>

    <template v-if="step === 'pick'">
      <div class="renew-number">
        <p class="eyebrow">NUMBER <span v-if="countryCode || options?.country_code">/ {{ countryCode || options?.country_code }}</span></p>
        <p class="mono">{{ formatPhone(phoneDisplay || options?.phone_number || '') || '—' }}</p>
      </div>
      <DeskState v-if="loading" kind="loading" icon="clock" title="正在读取续费套餐…" />
      <DeskState v-else-if="error && !options" kind="error" title="无法读取续费套餐" :hint="error">
        <template #action><AppButton size="sm" variant="outline" @click="load">重试</AppButton></template>
      </DeskState>
      <DeskState v-else-if="!packages.length" icon="ticket" title="没有可续费套餐" hint="暂未返回可用套餐，可稍后重试。">
        <template #action><AppButton size="sm" variant="outline" @click="load">重新读取</AppButton></template>
      </DeskState>
      <p v-if="isDial && !loading && packages.length" class="notice info" role="note">
        <Icon name="info" :size="15" />
        <span>Dial 号码按 $1.50/月从账号余额扣费<template v-if="expireAt">，真实到期约 <strong class="mono">{{ shortTime(expireAt, 'upstream') }}</strong>（{{ dialExpiry.text }}）</template>；
        套餐时长不得超过真实到期，超期会被拒绝。续费为认领确认，不产生真实付款。</span>
      </p>
      <fieldset v-if="!loading && packages.length" class="renew-options" :disabled="submitting">
        <legend>选择续费套餐</legend>
        <label v-for="p in packages" :key="p.id" class="renew-plan">
          <input v-model="selected" type="radio" name="renewal-package" :value="p.id" @change="error = ''" />
          <span class="renew-label">{{ p.label }}<span v-if="dialPackageInfo(p.id)" class="faint renew-plan-hint"> · {{ dialPackageInfo(p.id)?.hint }}</span></span>
          <span v-if="p.recommended" class="recommendation">推荐</span>
          <strong class="mono">{{ formatAmount(p.buy_price, 'USD') }}</strong>
        </label>
      </fieldset>
      <p v-if="options && error" class="notice bad" role="alert">{{ error }}</p>
    </template>

    <template v-else-if="step === 'pay' && order">
      <PaymentTicket :order="order" open-label="打开付款页" />
      <p v-if="payHint" class="notice" :class="payTone" :role="payTone === 'bad' ? 'alert' : 'status'">{{ payHint }}</p>
      <p class="renew-hint faint">若先关闭弹窗，仍可在<RouterLink to="/admin/orders" class="renew-link" @click="setOpen(false)">订单清单</RouterLink>查看这笔续费订单。</p>
    </template>

    <div v-else-if="step === 'done'" class="renew-done" role="status">
      <Icon name="checkCircle" :size="23" />
      <div>
        <p>号码 <strong class="mono">{{ formatPhone(phoneDisplay || order?.phone_display || '') || '—' }}</strong> 已续费</p>
        <p class="faint renew-hint">{{ isDial ? '认领时长已延长（不超过真实到期），返回号码页面查看。' : '返回号码页面即可查看更新后的有效期。' }}</p>
      </div>
    </div>

    <template #footer>
      <div class="renew-footer">
        <template v-if="step === 'pick'">
          <AppButton variant="ghost" :disabled="submitting" @click="setOpen(false)">取消</AppButton>
          <AppButton variant="primary" :loading="submitting || checking" :disabled="!selected || loading" @click="createOrder">{{ isDial ? '确认续费认领' : '生成续费支付链接' }}</AppButton>
        </template>
        <template v-else-if="step === 'pay'">
          <AppButton variant="ghost" :disabled="checking" @click="setOpen(false)">关闭</AppButton>
          <AppButton variant="primary" :loading="checking" @click="checkPaid">已完成支付</AppButton>
        </template>
        <AppButton v-else variant="primary" @click="setOpen(false)">完成</AppButton>
      </div>
    </template>
  </AppModal>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { useMessage } from '@/feedback'
import AppModal from './AppModal.vue'
import AppButton from './AppButton.vue'
import DeskState from './admin/DeskState.vue'
import PaymentTicket from './admin/PaymentTicket.vue'
import Icon from './Icon.vue'
import { apiGet, apiPost } from '@/api/client'
import type { OrderCheckResult, OrderCreated, RenewOptions } from '@/api/types'
import { formatAmount, formatPhone } from '@/utils/format'
import { shortTime } from '@/utils/time'
import {
  dialExpiryInfo, dialPackageInfo, friendlyDialOrderError, isDialOrder, isDialProvider,
} from '@/utils/dial'

const props = withDefaults(defineProps<{
  modelValue: boolean
  numberId: number | null
  phoneDisplay?: string
  countryCode?: string
  /** Dial 真实到期（估算），用于套餐时长提示。 */
  expireAt?: string | null
}>(), { phoneDisplay: '', countryCode: '', expireAt: null })

const emit = defineEmits<{ 'update:modelValue': [value: boolean]; paid: [] }>()
const message = useMessage()

type Step = 'pick' | 'pay' | 'done'
const stages: { key: Step; label: string; index: string }[] = [
  { key: 'pick', label: '选套餐', index: '01' },
  { key: 'pay', label: '去付款', index: '02' },
  { key: 'done', label: '确认生效', index: '03' },
]
const step = ref<Step>('pick')
const loading = ref(false)
const submitting = ref(false)
const checking = ref(false)
const error = ref('')
const payHint = ref('')
const payTone = ref<'warn' | 'bad'>('warn')
const options = ref<RenewOptions | null>(null)
const selected = ref('')
const order = ref<OrderCreated | null>(null)
const packages = computed(() => options.value?.packages ?? [])
const isDial = computed(() => isDialProvider(options.value?.provider)
  || packages.value.some((p) => dialPackageInfo(p.id)))
const dialExpiry = computed(() => dialExpiryInfo(props.expireAt, Date.now()))
let sessionVersion = 0

function setOpen(value: boolean) {
  if (!value && (submitting.value || checking.value)) return
  emit('update:modelValue', value)
}

function reset() {
  step.value = 'pick'
  loading.value = false
  submitting.value = false
  checking.value = false
  error.value = ''
  payHint.value = ''
  options.value = null
  selected.value = ''
  order.value = null
}

async function load() {
  const id = props.numberId
  if (!props.modelValue || loading.value) return
  if (id === null) {
    error.value = '号码编号缺失，请关闭后从号码列表重试。'
    return
  }
  const version = sessionVersion
  loading.value = true
  error.value = ''
  try {
    const data = await apiGet<RenewOptions>(`/admin/numbers/${id}/renew-options`)
    if (version !== sessionVersion) return
    options.value = data
    selected.value = (data.packages.find((p) => p.recommended) ?? data.packages[0])?.id ?? ''
  } catch (err) {
    if (version === sessionVersion) error.value = err instanceof Error ? err.message : '套餐加载失败'
  } finally {
    if (version === sessionVersion) loading.value = false
  }
}

watch(() => [props.modelValue, props.numberId] as const, ([open]) => {
  sessionVersion++
  reset()
  if (open) void load()
}, { immediate: true })
onBeforeUnmount(() => { sessionVersion++ })

async function createOrder() {
  const id = props.numberId
  if (id === null || !selected.value || loading.value || submitting.value) return
  const version = sessionVersion
  submitting.value = true
  error.value = ''
  try {
    const created = await apiPost<OrderCreated>(`/admin/numbers/${id}/renew`, { package_id: selected.value })
    if (version !== sessionVersion) return
    order.value = created
    payHint.value = ''
    if (isDialOrder(created)) {
      // Dial 伪支付：不跳支付页，直接确认激活认领。
      submitting.value = false
      await checkPaid()
      return
    }
    step.value = 'pay'
  } catch (err) {
    if (version === sessionVersion) {
      error.value = friendlyDialOrderError(
        err instanceof Error ? err.message : '生成支付链接失败')
    }
  } finally {
    if (version === sessionVersion) submitting.value = false
  }
}

async function checkPaid() {
  if (!order.value || checking.value) return
  const version = sessionVersion
  checking.value = true
  payHint.value = ''
  try {
    const res = await apiPost<OrderCheckResult>(`/admin/orders/${order.value.order_no}/check`)
    if (version !== sessionVersion) return
    order.value = { ...order.value, status: res.status }
    if (res.status === 'paid') {
      step.value = 'done'
      message.success(isDial.value ? '续费认领已确认' : '续费成功，号码到期时间已延长')
      emit('paid')
    } else if (res.status === 'pending') {
      payTone.value = 'warn'
      payHint.value = res.message || '渠道尚未确认付款，请稍后重试。'
      if (step.value !== 'pay') error.value = `认领确认中：${payHint.value} 可在订单清单查看。`
    } else {
      payTone.value = 'bad'
      payHint.value = res.message || (res.status === 'expired' ? '支付链接已过期' : '支付失败')
      if (step.value !== 'pay') error.value = payHint.value
    }
  } catch (err) {
    if (version === sessionVersion) {
      payTone.value = 'bad'
      payHint.value = err instanceof Error ? err.message : '查询支付状态失败'
      if (step.value !== 'pay') error.value = `认领确认失败：${payHint.value} 可在订单清单重试确认。`
    }
  } finally {
    if (version === sessionVersion) checking.value = false
  }
}
</script>

<style scoped>
.renew-steps {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  border-block: 1px solid var(--line);
}
.renew-steps li {
  padding: 6px 4px;
  border-bottom: 2px solid transparent;
  color: var(--ink-2);
  font-size: var(--fs-12, 12px);
}
.renew-steps li + li { border-left: 1px solid var(--line); padding-inline-start: 7px; }
.renew-steps li[aria-current='step'] { color: var(--acc); border-bottom-color: currentColor; font-weight: 700; }
.renew-number { overflow-wrap: anywhere; }
.renew-number > .mono { font-size: var(--fs-21, 21px); line-height: 1.25; font-weight: 700; margin-top: 4px; }
.renew-options { min-inline-size: 0; padding: 0; margin: 0; border: 0; }
.renew-options legend { padding: 0; margin-bottom: 4px; font-weight: 600; }
.renew-plan {
  display: flex; align-items: center; flex-wrap: wrap; gap: 5px 9px;
  min-height: 44px; padding: 8px 4px; border-top: 1px solid var(--line);
  overflow-wrap: anywhere; cursor: pointer;
}
.renew-plan:last-child { border-bottom: 1px solid var(--line); }
.renew-plan:has(input:checked) { background: var(--acc-soft); }
.renew-plan input { margin: 0; accent-color: var(--acc); flex: none; }
.renew-label { flex: 1 1 8ch; min-width: 0; }
.recommendation { color: var(--acc); font-size: var(--fs-12, 12px); }
.renew-hint { font-size: var(--fs-13, 13px); }
.renew-plan-hint { font-size: var(--fs-12, 12px); }
.renew-link { color: var(--acc); text-decoration: underline; text-underline-offset: 3px; }
.renew-done { display: flex; align-items: flex-start; gap: 10px; overflow-wrap: anywhere; }
.renew-done > svg { color: var(--ok); flex: none; }
.renew-done p + p { margin-top: 3px; }
.renew-footer { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; }
@media (pointer: coarse) { .renew-footer .btn { min-height: 44px; } }
</style>

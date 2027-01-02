<template>
  <div class="payment-ticket">
    <div class="ticket-id">
      <div class="ticket-id-copy">
        <p class="eyebrow">PAYMENT TICKET</p>
        <p class="ticket-phone" :class="{ mono: !randomPending }">{{ ticketPhone }}</p>
        <p class="faint">订单号 <span class="mono">{{ order.order_no }}</span></p>
        <p v-if="providerLabel" class="faint">上游插件 {{ providerLabel }}</p>
      </div>
      <StatusTag :status="order.status" />
    </div>

    <dl class="ticket-amounts">
      <div>
        <dt>{{ order.channel_amount != null ? '渠道金额' : '订单金额' }}</dt>
        <dd class="mono ticket-amount">{{ due }}</dd>
        <dd v-if="order.channel_amount != null" class="faint base-amount">订单金额 <span class="mono">{{ base }}</span></dd>
      </div>
      <div>
        <dt>支付截止</dt>
        <dd v-if="order.expire_at" class="ticket-count"><Countdown :to="order.expire_at" /></dd>
        <dd v-else class="faint">未提供</dd>
        <dd v-if="order.expire_at" class="mono faint base-amount" :title="fullTime(order.expire_at, 'upstream')">{{ shortTime(order.expire_at, 'upstream') }}</dd>
      </div>
    </dl>

    <div class="ticket-actions" v-if="url && canPay">
      <a :href="url" class="btn btn-primary btn-sm" target="_blank" rel="noopener noreferrer">
        <Icon name="external" :size="15" /> {{ openLabel }}
      </a>
      <CopyButton :text="url" label="复制链接" variant="outline" />
    </div>
    <p v-else-if="pseudo" class="notice info" role="status">Dial 认领订单，无需付款，确认后自动激活。</p>
    <p v-else-if="canPay" class="notice warn" role="status">没有可用的安全支付链接，可从订单清单查看或更换链接。</p>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import CopyButton from '@/components/CopyButton.vue'
import Countdown from '@/components/Countdown.vue'
import Icon from '@/components/Icon.vue'
import StatusTag from '@/components/StatusTag.vue'
import type { OrderCreated } from '@/api/types'
import { formatAmount, formatPhone } from '@/utils/format'
import { RANDOM_SUMMARY, normalizeAssignment } from '@/utils/candidates'
import { fullTime, shortTime } from '@/utils/time'
import { paymentHref } from './paymentHref'
import { isPseudoPayUrl } from '@/utils/dial'

const props = withDefaults(defineProps<{ order: OrderCreated; openLabel?: string; providerName?: string }>(), {
  openLabel: '打开支付宝付款',
})

// US/AU 随机分配：支付确认前没有具体号码，不展示空号码。
const providerLabel = computed(() => props.providerName?.trim() || props.order.provider || '')
const randomPending = computed(() =>
  normalizeAssignment(props.order.assignment) === 'random' && !props.order.phone_number.trim())
const ticketPhone = computed(() => randomPending.value
  ? RANDOM_SUMMARY
  : formatPhone(props.order.phone_number, props.order.phone_display) || '—')
const url = computed(() => paymentHref(props.order.pay_url))
const pseudo = computed(() => isPseudoPayUrl(props.order.pay_url))
const canPay = computed(() => props.order.status === 'created' || props.order.status === 'pending')
const base = computed(() => formatAmount(props.order.amount ?? props.order.paid_amount, props.order.currency))
const due = computed(() => props.order.channel_amount != null
  ? formatAmount(props.order.channel_amount, props.order.channel_currency)
  : base.value,
)
</script>

<style scoped>
.payment-ticket { display: grid; gap: 12px; min-width: 0; overflow-wrap: anywhere; }
.ticket-id {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 6px 12px;
}
.ticket-id-copy { min-width: 0; }
.ticket-phone {
  margin: 4px 0 5px;
  color: var(--ink-1);
  font-size: var(--fs-21, 21px);
  font-weight: 700;
  line-height: 1.25;
}
.ticket-id .faint, .base-amount, dt { font-size: var(--fs-12, 12px); }
.ticket-amounts {
  display: grid;
  grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr);
  align-items: start;
  gap: 8px 12px;
  padding: 12px 0;
  margin: 0;
  border-block: 1px solid var(--line);
}
.ticket-amounts > div + div { border-inline-start: 1px solid var(--line); padding-inline-start: 12px; }
dt { color: var(--ink-3); margin-bottom: 3px; }
dd { margin: 0; }
.ticket-amount, .ticket-count { font-size: var(--fs-21, 21px); font-weight: 700; line-height: 1.3; }
.base-amount { margin-top: 3px; }
.ticket-actions { display: flex; flex-wrap: wrap; gap: 8px; }
@media (pointer: coarse) { .ticket-actions .btn { min-height: 44px; } }
</style>

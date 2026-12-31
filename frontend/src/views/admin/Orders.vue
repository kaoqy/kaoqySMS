<template>
  <div class="orders-ledger">
    <section class="orders-sheet" aria-labelledby="orders-ledger-title" :aria-busy="loading">
      <header class="orders-head">
        <div>
          <p class="eyebrow">ORDER LEDGER</p>
          <h2 id="orders-ledger-title" class="section-title">订单清单</h2>
        </div>
        <div class="order-actions">
          <AppButton size="sm" variant="outline" :loading="loading" @click="load">
            <template #icon><Icon name="refresh" :size="15" /></template>
            刷新
          </AppButton>
          <RouterLink to="/admin/orders/new" class="btn btn-primary btn-sm"><Icon name="plus" :size="15" /> 选号下单</RouterLink>
        </div>
      </header>
      <div class="orders-filters">
        <DeskFilters :model-value="status" :options="ORDER_STATUS_FILTERS" label="按订单状态筛选" @update:model-value="setStatus" />
      </div>
      <p v-if="!error && !loading" class="order-count faint" role="status">显示 <strong class="mono">{{ rows.length }}</strong> / <strong class="mono">{{ total }}</strong> 笔订单</p>
      <div v-if="renewedLink" class="notice ok renewed-link">
        <p role="status">订单 <span class="mono">{{ renewedLink.orderNo }}</span> 的新链接已生成，旧链接已失效。</p>
        <div class="order-actions">
          <a class="btn btn-outline btn-sm" :href="renewedLink.href" target="_blank" rel="noopener noreferrer"><Icon name="external" :size="15" /> 打开新链接</a>
          <CopyButton :text="renewedLink.href" label="复制新链接" />
          <AppButton size="sm" variant="ghost" @click="renewedLink = null">关闭提示</AppButton>
        </div>
      </div>

      <DeskState v-if="error" kind="error" title="无法读取订单清单" :hint="error">
        <template #action><AppButton variant="outline" size="sm" @click="load">重试</AppButton></template>
      </DeskState>
      <DeskState v-else-if="loading && !rows.length" kind="loading" icon="clock" title="正在读取订单…" />
      <DeskState v-else-if="!rows.length" :icon="status ? 'search' : 'receipt'" :title="status ? '没有匹配的订单' : '尚无订单'" :hint="status ? '试试其他状态，或返回全部订单。' : '购买或续费生成的订单会出现在这里。'">
        <template v-if="status" #action><AppButton variant="outline" size="sm" @click="setStatus('')">查看全部</AppButton></template>
      </DeskState>

      <template v-if="rows.length">
        <div class="order-columns eyebrow" aria-hidden="true"><span>号码 / 订单号</span><span>状态</span><span>金额</span><span>创建 / 截止</span></div>
        <ul class="orders-list" role="list">
          <li v-for="o in rows" :key="o.id" class="order-row">
            <div class="order-identity">
              <button type="button" class="order-link mono" aria-haspopup="dialog" :aria-label="`查看订单 ${o.order_no} 详情`" @click="openDetail(o.order_no)">
                {{ formatPhone(o.phone_number || '') || '号码未知' }} <Icon name="chevronRight" :size="14" />
              </button>
              <p class="mono faint order-no">{{ o.order_no }}</p>
            </div>
            <div class="order-status"><StatusTag :status="o.status" /></div>
            <div class="order-amount">
              <span class="amount-label">{{ o.channel_amount != null ? '渠道金额' : '订单金额' }}</span>
              <strong class="mono">{{ rowAmount(o) }}</strong>
            </div>
            <div class="order-times">
              <div><span>创建</span> <time v-if="o.created_at" :datetime="o.created_at" :title="fullTime(o.created_at)" class="mono">{{ shortTime(o.created_at) }}</time><span v-else>—</span></div>
              <div><span>截止</span> <Countdown v-if="isPending(o) && o.expire_at" :to="o.expire_at" /><time v-else-if="o.expire_at" :datetime="o.expire_at" :title="fullTime(o.expire_at, 'upstream')" class="mono">{{ shortTime(o.expire_at, 'upstream') }}</time><span v-else>—</span></div>
            </div>
            <div class="order-actions row-actions">
              <AppButton v-if="isPending(o)" size="sm" variant="outline" :loading="busy === `check:${o.id}`" :disabled="!!busy" @click="check(o)">已完成支付</AppButton>
              <a v-if="rowPaymentHref(o)" class="btn btn-ghost btn-sm" :href="rowPaymentHref(o)" target="_blank" rel="noopener noreferrer">
                打开付款 <Icon name="external" :size="13" />
              </a>
              <AppButton v-if="o.pay_url && o.status !== 'paid'" size="sm" variant="ghost" :loading="busy === `url:${o.id}`" :disabled="!!busy" @click="confirmRefresh(o)">换链接</AppButton>
              <AppButton v-if="o.status !== 'paid' && o.status !== 'cancelled'" size="sm" variant="ghost" class="danger-action" :loading="busy === `cancel:${o.id}`" :disabled="!!busy" @click="confirmCancel(o)">取消订单</AppButton>
            </div>
          </li>
        </ul>
      </template>
    </section>

    <AppModal v-model="showDetail" title="订单详情" :subtitle="detailOrderNo" wide>
      <DeskState v-if="detailLoading" kind="loading" icon="clock" title="正在读取订单详情…" />
      <DeskState v-else-if="detailError" kind="error" title="无法读取订单详情" :hint="detailError">
        <template #action><AppButton variant="outline" size="sm" @click="openDetail(detailOrderNo)">重试</AppButton></template>
      </DeskState>
      <div v-else-if="detail" class="detail" :key="detail.id">
        <header class="detail-title">
          <div>
            <p class="eyebrow">ORDER RECORD</p>
            <h2 class="mono">{{ formatPhone(detail.phone_number) }}</h2>
            <p class="faint">创建于 {{ fullTime(detail.created_at) }}</p>
          </div>
          <StatusTag :status="detail.status" />
        </header>
        <section class="detail-section" aria-label="金额与时间">
          <h3>金额与时间</h3>
          <dl class="detail-fields">
            <div><dt>订单金额</dt><dd class="mono">{{ formatAmount(detail.amount, detail.currency) }}</dd></div>
            <div><dt>渠道金额</dt><dd class="mono">{{ formatAmount(detail.channel_amount, detail.channel_currency) }}</dd></div>
            <div><dt>截止时间</dt><dd class="mono">{{ fullTime(detail.expire_at, 'upstream') }}</dd></div>
            <div v-if="detail.paid_at"><dt>支付时间</dt><dd class="mono">{{ fullTime(detail.paid_at) }}</dd></div>
          </dl>
        </section>
        <section class="detail-section" aria-label="订单归属">
          <h3>订单归属</h3>
          <dl class="detail-fields">
            <div><dt>账号</dt><dd class="mono">#{{ detail.account_id }}</dd></div>
            <div><dt>套餐 ID</dt><dd class="mono">{{ detail.package_id }}</dd></div>
            <div v-if="detail.out_trade_no"><dt>上游单号</dt><dd class="mono">{{ detail.out_trade_no }}</dd></div>
            <div v-if="detail.upstream_result_code"><dt>上游返回</dt><dd class="mono">{{ detail.upstream_result_code }}</dd></div>
          </dl>
        </section>
        <p v-if="detail.error_msg" class="notice bad" role="alert">{{ detail.error_msg }}</p>
        <section v-if="detail.number" class="detail-section" aria-label="关联号码">
          <h3>关联号码</h3>
          <dl class="detail-fields">
            <div><dt>号码</dt><dd><RouterLink :to="`/admin/numbers/${detail.number.id}`" class="mono text-link" @click="showDetail = false">{{ formatPhone(detail.number.phone_display) }}</RouterLink></dd></div>
            <div><dt>号码状态</dt><dd><StatusTag :status="detail.number.status" /></dd></div>
            <div><dt>前台公开</dt><dd>{{ detail.number.is_public ? '是' : '否' }}</dd></div>
          </dl>
        </section>
        <div v-if="detailUrl" class="order-actions">
          <a class="btn btn-outline btn-sm" :href="detailUrl" target="_blank" rel="noopener noreferrer"><Icon name="external" :size="15" /> 打开付款</a>
          <CopyButton :text="detailUrl" label="复制链接" />
        </div>
        <p v-else-if="isPending(detail) && detail.pay_url" class="notice warn" role="status">付款链接格式不安全，请从清单重新生成。</p>
      </div>
    </AppModal>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { useDialog, useMessage } from 'naive-ui'
import AppButton from '@/components/AppButton.vue'
import AppModal from '@/components/AppModal.vue'
import CopyButton from '@/components/CopyButton.vue'
import Countdown from '@/components/Countdown.vue'
import DeskFilters from '@/components/admin/DeskFilters.vue'
import DeskState from '@/components/admin/DeskState.vue'
import { paymentHref } from '@/components/admin/paymentHref'
import Icon from '@/components/Icon.vue'
import StatusTag from '@/components/StatusTag.vue'
import { apiGet, apiPost, ApiError } from '@/api/client'
import type { OrderCheckResult, OrderDetail, OrderRow, Paged, PayUrlResult } from '@/api/types'
import { ORDER_STATUS_FILTERS, statusMeta } from '@/utils/labels'
import { formatAmount, formatPhone } from '@/utils/format'
import { fullTime, shortTime } from '@/utils/time'

const message = useMessage()
const dialog = useDialog()
const rows = ref<OrderRow[]>([])
const total = ref(0)
const loading = ref(true)
const error = ref('')
const status = ref('')
const busy = ref<string | null>(null)
const renewedLink = ref<{ orderNo: string; href: string } | null>(null)
const showDetail = ref(false)
const detailLoading = ref(false)
const detailError = ref('')
const detailOrderNo = ref('')
const detail = ref<OrderDetail | null>(null)
const detailUrl = computed(() => detail.value ? rowPaymentHref(detail.value) : undefined)
let listVersion = 0
let detailVersion = 0

function isPending(o: OrderRow) {
  return o.status === 'pending' || o.status === 'created'
}

function rowPaymentHref(o: OrderRow) {
  return isPending(o) ? paymentHref(o.pay_url) : undefined
}

function rowAmount(o: OrderRow) {
  return o.channel_amount == null ? formatAmount(o.amount, o.currency) : formatAmount(o.channel_amount, o.channel_currency)
}

async function load() {
  const version = ++listVersion
  loading.value = true
  error.value = ''
  try {
    const data = await apiGet<Paged<OrderRow>>('/admin/orders', { page: 1, size: 100, status: status.value || undefined })
    if (listVersion !== version) return
    rows.value = data.items
    total.value = data.total
    const updated = data.items.find((row) => row.order_no === renewedLink.value?.orderNo)
    if (updated && !rowPaymentHref(updated)) renewedLink.value = null
  } catch (err) {
    if (listVersion === version) error.value = err instanceof ApiError ? err.message : '加载订单失败'
  } finally {
    if (listVersion === version) loading.value = false
  }
}

function setStatus(value: string) {
  if (value === status.value) return
  status.value = value
  rows.value = []
  void load()
}

async function openDetail(orderNo: string) {
  const version = ++detailVersion
  detailOrderNo.value = orderNo
  showDetail.value = true
  detailLoading.value = true
  detailError.value = ''
  detail.value = null
  try {
    const response = await apiGet<OrderDetail>(`/admin/orders/${orderNo}`)
    if (detailVersion === version) detail.value = response
  } catch (err) {
    if (detailVersion === version) detailError.value = err instanceof ApiError ? err.message : '加载订单详情失败'
  } finally {
    if (detailVersion === version) detailLoading.value = false
  }
}

async function reloadOrderViews(o: OrderRow) {
  await load()
  if (showDetail.value && detailOrderNo.value === o.order_no) await openDetail(o.order_no)
}

async function check(o: OrderRow) {
  if (busy.value) return
  busy.value = `check:${o.id}`
  try {
    const data = await apiPost<OrderCheckResult>(`/admin/orders/${o.order_no}/check`)
    if (renewedLink.value?.orderNo === o.order_no && data.status !== 'pending') renewedLink.value = null
    if (data.status === 'paid') message.success('已确认支付，号码资料已更新')
    else message.warning(data.message || `当前状态：${statusMeta(data.status).label}`)
    await reloadOrderViews(o)
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '查询支付状态失败')
  } finally {
    busy.value = null
  }
}

function confirmRefresh(o: OrderRow) {
  if (busy.value) return
  dialog.warning({
    title: '更换支付链接？',
    content: `生成订单 ${o.order_no} 的新链接会使旧链接失效。如果已付款，请先点击「已完成支付」查询。`,
    positiveText: '生成新链接',
    negativeText: '保留旧链接',
    onPositiveClick: () => { void refreshUrl(o) },
  })
}

async function refreshUrl(o: OrderRow) {
  if (busy.value) return
  busy.value = `url:${o.id}`
  renewedLink.value = null
  try {
    const data = await apiGet<PayUrlResult>(`/admin/orders/${o.order_no}/pay-url`)
    const current = rows.value.find((row) => row.id === o.id)
    if (current) {
      current.pay_url = data.pay_url
      current.status = 'pending'
    }
    const href = paymentHref(data.pay_url)
    if (href) {
      renewedLink.value = { orderNo: o.order_no, href }
      message.success('新链接已生成，请从清单打开付款。')
    } else message.warning('新链接格式不安全，请从订单清单再试。')
    await reloadOrderViews(o)
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '生成链接失败')
  } finally {
    busy.value = null
  }
}

function confirmCancel(o: OrderRow) {
  if (busy.value) return
  dialog.warning({
    title: '取消订单？',
    content: `确认取消订单 ${o.order_no}？取消后不要再使用该支付链接。`,
    positiveText: '取消订单',
    negativeText: '保留订单',
    onPositiveClick: () => { void cancel(o) },
  })
}

async function cancel(o: OrderRow) {
  if (busy.value) return
  busy.value = `cancel:${o.id}`
  try {
    await apiPost(`/admin/orders/${o.order_no}/cancel`)
    if (renewedLink.value?.orderNo === o.order_no) renewedLink.value = null
    message.success('订单已取消')
    await reloadOrderViews(o)
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '取消订单失败')
  } finally {
    busy.value = null
  }
}

onMounted(load)
</script>

<style scoped>
.orders-ledger { min-width: 0; container-type: inline-size; }
.orders-sheet {
  --order-pad: clamp(14px, 2vw, 24px);
  --order-columns: minmax(0, 1.8fr) minmax(0, .7fr) minmax(0, .85fr) minmax(0, 1.2fr);
  min-width: 0;
  border: 1px solid var(--line);
  border-radius: var(--r-lg, 12px);
  background: var(--surface);
}
.orders-head { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px 16px; padding: 15px var(--order-pad); border-bottom: 1px solid var(--line); }
.orders-head h2 { margin-top: 3px; }
.orders-filters, .order-count { padding-inline: var(--order-pad); }
.orders-filters { border-bottom: 1px solid var(--line); }
.order-count { padding-block: 9px; font-size: var(--fs-12, 12px); }
.renewed-link { margin: 10px var(--order-pad); align-items: flex-start; }
.order-columns, .order-row { display: grid; grid-template-columns: var(--order-columns); gap: 8px 14px; min-width: 0; padding-inline: var(--order-pad); }
.order-columns { padding-block: 8px; background: var(--bg); border-block: 1px solid var(--line); }
.order-row { padding-block: 12px; overflow-wrap: anywhere; align-items: start; }
.order-row + .order-row { border-top: 1px solid var(--line); }
.order-link {
  display: inline-flex; align-items: center; gap: 4px; min-height: 40px; padding-block: 4px; max-width: 100%;
  border: 0; padding: 0; background: none; color: var(--acc); cursor: pointer;
  text-align: start; font-weight: 700; font-size: var(--fs-16, 16px); line-height: 1.25;
}
.order-link:hover { text-decoration: underline; text-underline-offset: 3px; }
.order-link svg { flex: none; }
.order-no, .amount-label, .order-times { font-size: var(--fs-12, 12px); }
.order-amount { display: flex; flex-direction: column; }
.amount-label, .order-times > div > span:first-child { color: var(--ink-3); }
.order-actions { display: flex; align-items: center; gap: 6px 8px; flex-wrap: wrap; min-width: 0; }
.row-actions { grid-column: 1 / -1; }
.danger-action { color: var(--bad); }
.detail { display: grid; gap: 16px; min-width: 0; overflow-wrap: anywhere; }
.detail-title { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px 14px; flex-wrap: wrap; }
.detail-title > div { min-width: 0; }
.detail-title h2 { font-size: var(--fs-21, 21px); margin: 3px 0; }
.detail-section { border-top: 1px solid var(--line); padding-top: 10px; }
.detail-section h3 { margin-bottom: 5px; font-size: var(--fs-14, 14px); }
.detail-fields { display: grid; gap: 6px; margin: 0; }
.detail-fields > div { display: grid; grid-template-columns: minmax(0, 7em) minmax(0, 1fr); align-items: baseline; gap: 8px; }
.detail-fields dt { color: var(--ink-3); }
.detail-fields dd { min-width: 0; margin: 0; }
.text-link { color: var(--acc); text-decoration: underline; text-underline-offset: 3px; display: inline-flex; align-items: center; min-height: 40px; }

@container (max-width: 650px) {
  .order-columns { display: none; }
  .orders-list { border-top: 1px solid var(--line); }
  .orders-sheet { --order-columns: minmax(0, 1.4fr) minmax(0, .6fr); }
  .order-link { font-size: var(--fs-15, 15px); white-space: nowrap; }
  .order-no { white-space: nowrap; }
  .order-status { justify-self: end; }
  .order-times { justify-self: end; }
  .row-actions { border-top: 1px solid var(--line); padding-top: 7px; }
}
@media (pointer: coarse) {
  .orders-sheet .btn, .order-link { min-height: 44px; }
}
</style>

<template>
  <div class="orders">
    <div class="toolbar">
      <div class="pills" role="group" aria-label="按状态筛选订单">
        <button
          v-for="f in ORDER_STATUS_FILTERS"
          :key="f.value"
          type="button"
          class="pill-btn"
          :class="{ active: status === f.value }"
          :aria-pressed="status === f.value"
          @click="setStatus(f.value)"
        >
          {{ f.label }}
        </button>
      </div>
      <div class="toolbar-right">
        <span class="faint total">共 <strong class="mono">{{ total }}</strong> 笔</span>
        <AppButton size="sm" variant="ghost" :loading="loading" @click="load">
          <template #icon><Icon name="refresh" :size="14" /></template>
          刷新
        </AppButton>
        <RouterLink to="/admin/orders/new" class="btn btn-primary btn-sm">
          <Icon name="plus" :size="14" />
          去下单
        </RouterLink>
      </div>
    </div>

    <div v-if="error" class="notice bad" role="alert">
      <Icon name="alert" :size="15" />
      <span>{{ error }}</span>
      <button type="button" class="btn btn-sm btn-outline" @click="load">重试</button>
    </div>

    <div class="card table-card">
      <div v-if="loading && rows.length === 0" class="sk-rows" aria-busy="true">
        <div v-for="i in 6" :key="i" class="sk" style="height: 44px" />
      </div>

      <EmptyState
        v-else-if="rows.length === 0"
        icon="receipt"
        title="还没有订单"
        hint="去「选号下单」拉一批号码，选中套餐后生成支付链接。支付完成后号码会自动入库。"
      >
        <template #action>
          <RouterLink to="/admin/orders/new" class="btn btn-primary btn-sm">去选号下单</RouterLink>
        </template>
      </EmptyState>

      <div v-else class="table-wrap">
        <table class="data">
          <thead>
            <tr>
              <th scope="col">订单号</th>
              <th scope="col">号码</th>
              <th scope="col">金额</th>
              <th scope="col">状态</th>
              <th scope="col">创建</th>
              <th scope="col">截止</th>
              <th scope="col" class="col-actions">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="o in rows" :key="o.id">
              <td>
                <button type="button" class="order-link mono" @click="openDetail(o)">
                  {{ o.order_no }}
                </button>
              </td>
              <td class="mono phone">{{ o.phone_number }}</td>
              <td class="mono amount">
                {{ formatAmount(o.channel_amount ?? o.amount, o.channel_currency ?? o.currency) }}
              </td>
              <td><StatusTag :status="o.status" /></td>
              <td class="faint nowrap">{{ shortTime(o.created_at) }}</td>
              <td class="faint nowrap">
                <span v-if="o.status === 'pending' || o.status === 'created'">
                  <Countdown :to="o.expire_at" />
                </span>
                <span v-else>{{ shortTime(o.expire_at) }}</span>
              </td>
              <td>
                <div class="row-actions">
                  <AppButton
                    v-if="o.status === 'pending' || o.status === 'created'"
                    size="sm"
                    variant="outline"
                    :loading="busy === `check:${o.id}`"
                    @click="check(o)"
                  >
                    已完成支付
                  </AppButton>
                  <a
                    v-if="o.pay_url"
                    class="btn btn-ghost btn-sm"
                    :href="o.pay_url"
                    target="_blank"
                    rel="noopener"
                  >
                    打开付款
                  </a>
                  <AppButton
                    v-if="o.pay_url"
                    size="sm"
                    variant="ghost"
                    :loading="busy === `url:${o.id}`"
                    @click="refreshUrl(o)"
                  >
                    换链接
                  </AppButton>
                  <AppButton
                    v-if="o.status !== 'paid' && o.status !== 'cancelled'"
                    size="sm"
                    variant="ghost"
                    class="danger-text"
                    :loading="busy === `cancel:${o.id}`"
                    @click="cancel(o)"
                  >
                    取消
                  </AppButton>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <n-drawer v-model:show="showDrawer" :width="452" placement="right">
      <div class="drawer" role="dialog" aria-label="订单详情">
        <header class="d-top">
          <span class="caps">订单详情</span>
          <button
            type="button"
            class="btn btn-ghost btn-sm btn-icon"
            aria-label="关闭订单详情"
            @click="showDrawer = false"
          >
            <Icon name="x" :size="15" />
          </button>
        </header>

        <div v-if="detailLoading" class="drawer-body" aria-busy="true">
          <div class="sk" style="height: 20px; width: 60%" />
          <div class="sk" style="height: 120px; margin-top: 14px" />
          <div class="sk" style="height: 80px; margin-top: 12px" />
        </div>

        <div v-else-if="detailError" class="drawer-body">
          <div class="notice bad">
            <Icon name="alert" :size="15" />
            <span>{{ detailError }}</span>
          </div>
        </div>

        <div v-else-if="detail" class="drawer-body">
          <header class="d-head">
            <div class="row wrap">
              <StatusTag :status="detail.status" />
              <span class="chip mono">{{ detail.order_no }}</span>
            </div>
            <h3 class="mono">{{ detail.phone_number }}</h3>
            <p class="faint">{{ fullTime(detail.created_at) }} 创建</p>
          </header>

          <section class="d-section">
            <div class="kv">
              <span>订单金额</span>
              <strong class="mono">{{ formatAmount(detail.amount, detail.currency) }}</strong>
            </div>
            <div class="kv">
              <span>渠道金额</span>
              <strong class="mono">
                {{ formatAmount(detail.channel_amount, detail.channel_currency) }}
              </strong>
            </div>
            <div class="kv">
              <span>账号</span>
              <span class="mono">#{{ detail.account_id }}</span>
            </div>
            <div class="kv">
              <span>套餐 ID</span>
              <span class="mono small">{{ detail.package_id }}</span>
            </div>
            <div class="kv">
              <span>截止时间</span>
              <span>{{ fullTime(detail.expire_at) }}</span>
            </div>
            <div v-if="detail.paid_at" class="kv">
              <span>支付时间</span>
              <span>{{ fullTime(detail.paid_at) }}</span>
            </div>
            <div v-if="detail.out_trade_no" class="kv">
              <span>上游单号</span>
              <span class="mono small">{{ detail.out_trade_no }}</span>
            </div>
            <div v-if="detail.upstream_result_code" class="kv">
              <span>上游返回</span>
              <span class="mono small">{{ detail.upstream_result_code }}</span>
            </div>
          </section>

          <div v-if="detail.error_msg" class="notice bad">
            <Icon name="alert" :size="15" />
            <span>{{ detail.error_msg }}</span>
          </div>

          <section v-if="detail.number" class="d-section">
            <h4>关联号码</h4>
            <div class="kv">
              <span>号码</span>
              <RouterLink :to="`/admin/numbers/${detail.number.id}`" class="mono link">
                {{ detail.number.phone_display }}
              </RouterLink>
            </div>
            <div class="kv">
              <span>号码状态</span>
              <StatusTag :status="detail.number.status" />
            </div>
            <div class="kv">
              <span>前台公开</span>
              <span>{{ detail.number.is_public ? '是' : '否' }}</span>
            </div>
          </section>

          <div v-if="detail.pay_url" class="d-actions">
            <a class="btn btn-outline btn-sm" :href="detail.pay_url" target="_blank" rel="noopener">
              <Icon name="external" :size="14" />
              打开付款
            </a>
            <CopyButton :text="detail.pay_url" label="复制链接" />
          </div>
        </div>
      </div>
    </n-drawer>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { NDrawer, useDialog, useMessage } from 'naive-ui'
import AppButton from '@/components/AppButton.vue'
import CopyButton from '@/components/CopyButton.vue'
import Countdown from '@/components/Countdown.vue'
import EmptyState from '@/components/EmptyState.vue'
import Icon from '@/components/Icon.vue'
import StatusTag from '@/components/StatusTag.vue'
import { apiGet, apiPost, ApiError } from '@/api/client'
import type { OrderCheckResult, OrderDetail, OrderRow, Paged, PayUrlResult } from '@/api/types'
import { ORDER_STATUS_FILTERS, statusMeta } from '@/utils/labels'
import { formatAmount } from '@/utils/format'
import { fullTime, shortTime } from '@/utils/time'

const message = useMessage()
const dialog = useDialog()

const rows = ref<OrderRow[]>([])
const total = ref(0)
const loading = ref(false)
const error = ref('')
const status = ref('')
const busy = ref<string | null>(null)

const showDrawer = ref(false)
const detailLoading = ref(false)
const detailError = ref('')
const detail = ref<OrderDetail | null>(null)

async function load() {
  if (loading.value) return
  loading.value = true
  error.value = ''
  try {
    const data = await apiGet<Paged<OrderRow>>('/admin/orders', {
      page: 1,
      size: 100,
      status: status.value || undefined,
    })
    rows.value = data.items
    total.value = data.total
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : '加载订单失败'
  } finally {
    loading.value = false
  }
}

function setStatus(v: string) {
  status.value = v
  void load()
}

async function openDetail(o: OrderRow) {
  showDrawer.value = true
  detailLoading.value = true
  detailError.value = ''
  detail.value = null
  try {
    detail.value = await apiGet<OrderDetail>(`/admin/orders/${o.order_no}`)
  } catch (err) {
    detailError.value = err instanceof ApiError ? err.message : '加载订单详情失败'
  } finally {
    detailLoading.value = false
  }
}

async function check(o: OrderRow) {
  if (busy.value) return
  busy.value = `check:${o.id}`
  try {
    const data = await apiPost<OrderCheckResult>(`/admin/orders/${o.order_no}/check`)
    if (data.status === 'paid') message.success('支付成功，号码已入库')
    else message.warning(data.message || `当前状态：${statusMeta(data.status).label}`)
    await load()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '查询失败')
  } finally {
    busy.value = null
  }
}

async function refreshUrl(o: OrderRow) {
  if (busy.value) return
  busy.value = `url:${o.id}`
  try {
    const data = await apiGet<PayUrlResult>(`/admin/orders/${o.order_no}/pay-url`)
    message.success('已生成新链接，旧链接作废')
    window.open(data.pay_url, '_blank', 'noopener')
    await load()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '生成链接失败')
  } finally {
    busy.value = null
  }
}

function cancel(o: OrderRow) {
  dialog.warning({
    title: '取消订单',
    content: `确认取消订单 ${o.order_no}？取消后支付链接会失效。`,
    positiveText: '取消订单',
    negativeText: '再想想',
    onPositiveClick: () => {
      void doCancel(o)
    },
  })
}

async function doCancel(o: OrderRow) {
  busy.value = `cancel:${o.id}`
  try {
    await apiPost(`/admin/orders/${o.order_no}/cancel`)
    message.success('已取消')
    await load()
    if (showDrawer.value && detail.value?.order_no === o.order_no) {
      void openDetail(o)
    }
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '取消失败')
  } finally {
    busy.value = null
  }
}

onMounted(load)
</script>

<style scoped>
.orders {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
}

.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-3);
  flex-wrap: wrap;
}

.toolbar-right {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
}

.total {
  font-size: var(--fs-11);
}

.total strong {
  color: var(--ink-1);
  font-size: var(--fs-12);
}

.pills {
  display: flex;
  align-items: center;
  gap: 3px;
  padding: 3px;
  border-radius: var(--r-full);
  background: var(--glass-bg-2);
  border: 1px solid var(--line);
  overflow-x: auto;
  max-width: 100%;
}

.pill-btn {
  height: 26px;
  padding: 0 11px;
  border: 0;
  border-radius: var(--r-full);
  background: transparent;
  color: var(--ink-2);
  font-family: inherit;
  font-size: var(--fs-12);
  font-weight: var(--fw-medium);
  cursor: pointer;
  white-space: nowrap;
  transition:
    background var(--t),
    color var(--t);
}

.pill-btn:hover {
  color: var(--ink-1);
}

.pill-btn.active {
  background: var(--acc-soft);
  color: var(--acc);
  font-weight: var(--fw-semibold);
}

/* ---------- table ---------- */

.table-card {
  overflow: hidden;
}

.sk-rows {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  padding: 14px;
}

.table-wrap {
  overflow-x: auto;
}

table.data {
  width: 100%;
  min-width: 900px;
  border-collapse: collapse;
  font-size: var(--fs-12);
}

thead th {
  text-align: left;
  font-size: var(--fs-10);
  font-weight: var(--fw-bold);
  letter-spacing: var(--ls-caps);
  text-transform: uppercase;
  color: var(--ink-3);
  padding: 10px 14px;
  border-bottom: 1px solid var(--line);
  background: var(--glass-bg-2);
  white-space: nowrap;
}

tbody td {
  padding: 10px 14px;
  border-bottom: 1px solid var(--line);
  color: var(--ink-2);
  vertical-align: middle;
}

tbody tr:last-child td {
  border-bottom: 0;
}

tbody tr {
  transition: background var(--t);
}

tbody tr:hover {
  background: var(--glass-bg-2);
}

.col-actions {
  text-align: right;
}

tbody td:last-child {
  text-align: right;
}

.order-link {
  border: 0;
  background: transparent;
  padding: 0;
  color: var(--ink-1);
  font-family: var(--font-mono);
  font-size: var(--fs-12);
  font-weight: var(--fw-semibold);
  cursor: pointer;
  transition: color var(--t);
}

.order-link:hover {
  color: var(--acc);
  text-decoration: underline;
  text-underline-offset: 3px;
}

.phone {
  color: var(--ink-2);
}

.amount {
  color: var(--ink-1);
  font-weight: var(--fw-semibold);
}

.nowrap {
  white-space: nowrap;
}

.row-actions {
  display: inline-flex;
  align-items: center;
  gap: var(--sp-1);
  justify-content: flex-end;
  opacity: 0.4;
  transition: opacity var(--t);
}

tbody tr:hover .row-actions,
tbody tr:focus-within .row-actions {
  opacity: 1;
}

.danger-text {
  color: var(--bad);
}

/* ---------- drawer ---------- */

.drawer {
  display: flex;
  flex-direction: column;
  height: 100%;
  background: var(--surface);
}

.d-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-2);
  padding: var(--sp-4) var(--sp-5);
  border-bottom: 1px solid var(--line);
}

.drawer-body {
  display: flex;
  flex-direction: column;
  gap: var(--sp-4);
  padding: var(--sp-5);
  overflow-y: auto;
}

.d-head {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
}

.d-head h3 {
  font-size: var(--fs-18);
  font-weight: var(--fw-bold);
  letter-spacing: var(--ls-tight);
  color: var(--ink-1);
}

.d-head p {
  font-size: var(--fs-11);
}

.d-section {
  display: flex;
  flex-direction: column;
  gap: 9px;
  padding: 14px;
  border-radius: var(--r-md);
  background: var(--glass-bg-2);
  border: 1px solid var(--line);
}

.d-section h4 {
  font-size: var(--fs-10);
  font-weight: var(--fw-bold);
  letter-spacing: var(--ls-caps);
  text-transform: uppercase;
  color: var(--ink-3);
}

.kv {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: var(--sp-3);
  font-size: var(--fs-12);
}

.kv > span:first-child {
  color: var(--ink-3);
  flex: none;
}

.kv strong {
  color: var(--ink-1);
  font-size: var(--fs-13);
}

.kv .small {
  font-size: var(--fs-11);
  color: var(--ink-2);
  word-break: break-all;
  text-align: right;
}

.link {
  color: var(--acc);
  text-decoration: underline;
  text-decoration-color: var(--acc-line);
  text-underline-offset: 3px;
}

.d-actions {
  display: flex;
  gap: var(--sp-2);
  flex-wrap: wrap;
}

@media (max-width: 720px) {
  .row-actions {
    opacity: 1;
  }
}
</style>

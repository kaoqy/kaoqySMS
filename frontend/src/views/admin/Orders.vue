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
        <ProviderFilter :model-value="provider" :providers="providerState.providers.value" @update:model-value="setProvider" />
      </div>
      <div v-if="!error && !loading" class="order-count">
        <p class="faint" role="status">
          显示 <strong class="mono">{{ visibleRows.length }}</strong> / 已加载 <strong class="mono">{{ rows.length }}</strong> / 共 <strong class="mono">{{ total }}</strong> 笔订单
          <template v-if="sort.state.value.key"> · 已加载内排序</template>
        </p>
        <div class="order-tools">
          <AppButton v-if="status || provider" size="sm" variant="ghost" @click="clearFilters">清除筛选</AppButton>
          <CopyButton :text="loadedOrderNos" label="复制已加载订单号" />
          <AppButton size="sm" variant="ghost" :disabled="!rows.length" @click="exportCsv">导出已加载 CSV</AppButton>
        </div>
      </div>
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
      <DeskState v-else-if="!rows.length" :icon="status || provider ? 'search' : 'receipt'" :title="status || provider ? '没有匹配的订单' : '尚无订单'" :hint="status || provider ? '试试其他状态或上游，或返回全部订单。' : '购买或续费生成的订单会出现在这里。'">
        <template v-if="status || provider" #action><AppButton variant="outline" size="sm" @click="clearFilters">查看全部</AppButton></template>
      </DeskState>

      <div v-if="selected.size" class="bulk-bar" role="region" aria-label="批量操作">
        <p role="status">已选 <strong class="mono">{{ selected.size }}</strong> 笔订单<template v-if="bulkProgress"> · {{ bulkProgress }}</template></p>
        <div class="order-actions">
          <AppButton size="sm" variant="outline" :disabled="!!busy" @click="bulkCheck">批量查询支付</AppButton>
          <AppButton size="sm" variant="outline" class="danger-action" :disabled="!!busy" @click="confirmBulkCancel">批量取消</AppButton>
          <AppButton size="sm" variant="ghost" :disabled="!!busy" @click="selected.clear()">清除选择</AppButton>
        </div>
      </div>

      <template v-if="rows.length">
        <div class="sort-bar-wrap">
          <ListSortBar :options="sort.options.value" :state="sort.state.value" note="已加载内排序" @pick="sort.pick" @flip="sort.flip" />
        </div>
        <div class="order-columns eyebrow">
          <SortHeader label="号码 / 订单号" sort-key="phone" :state="sort.state.value" @toggle="sort.toggle" />
          <SortHeader label="状态" sort-key="status" :state="sort.state.value" @toggle="sort.toggle" />
          <SortHeader label="金额" sort-key="amount" :state="sort.state.value" @toggle="sort.toggle" />
          <SortHeader label="创建 / 截止" sort-key="created" :state="sort.state.value" @toggle="sort.toggle" />
        </div>
        <ul class="orders-list" role="list">
          <li v-for="o in visibleRows" :key="o.id" class="order-row cv-row" :class="{ selected: selected.has(o.id) }">
            <div class="order-identity">
              <label v-if="isPending(o)" class="order-check">
                <input type="checkbox" :checked="selected.has(o.id)" :disabled="!!busy"
                  :aria-label="`选择订单 ${o.order_no}`" @change="toggleSelect(o.id, ($event.target as HTMLInputElement).checked)" />
              </label>
              <div>
                <button type="button" class="order-link mono" aria-haspopup="dialog" :aria-label="`查看订单 ${o.order_no} 详情`" @click="openDetail(o.order_no)">
                  {{ formatPhone(o.phone_number || '') || '号码未知' }} <Icon name="chevronRight" :size="14" />
                </button>
                <p class="mono faint order-no">{{ o.order_no }}</p>
                <ProviderBadge :provider="o.provider" :name="providerState.nameOf(o.provider)" />
              </div>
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
              <AppButton v-if="isPending(o)" size="sm" variant="outline" :loading="busy === `check:${o.id}`" :disabled="!!busy" @click="check(o)">{{ isDialOrder(o) ? '确认认领' : '已完成支付' }}</AppButton>
              <a v-if="rowPaymentHref(o)" class="btn btn-ghost btn-sm" :href="rowPaymentHref(o)" target="_blank" rel="noopener noreferrer">
                打开付款 <Icon name="external" :size="13" />
              </a>
              <AppButton v-if="o.pay_url && o.status !== 'paid' && !isPseudoPayUrl(o.pay_url)" size="sm" variant="ghost" :loading="busy === `url:${o.id}`" :disabled="!!busy" @click="confirmRefresh(o)">换链接</AppButton>
              <AppButton v-if="o.status !== 'paid' && o.status !== 'cancelled'" size="sm" variant="ghost" class="danger-action" :loading="busy === `cancel:${o.id}`" :disabled="!!busy" @click="confirmCancel(o)">取消订单</AppButton>
            </div>
          </li>
        </ul>
        <div v-if="visibleRows.length < sortedRows.length || hasMore" class="orders-more">
          <AppButton v-if="visibleRows.length < sortedRows.length" size="sm" variant="outline" @click="showMore">
            显示更多（已显示 {{ visibleRows.length }} / 已加载 {{ rows.length }}）
          </AppButton>
          <AppButton v-else size="sm" variant="outline" :loading="loadingMore" :disabled="loading" @click="loadMore">
            加载更多订单（已加载 {{ rows.length }} / 共 {{ total }}）
          </AppButton>
        </div>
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
          <span class="detail-tags">
            <ProviderBadge :provider="detail.provider" :name="providerState.nameOf(detail.provider)" />
            <StatusTag :status="detail.status" />
          </span>
        </header>
        <ol class="order-timeline" aria-label="订单进度">
          <li v-for="step in detailTimeline" :key="step.label" :class="{ done: step.done, current: step.current }">
            <span class="timeline-dot" aria-hidden="true" />
            <div>
              <strong>{{ step.label }}</strong>
              <p v-if="step.time" class="faint mono secondary">{{ step.time }}</p>
              <p v-else-if="step.hint" class="faint secondary">{{ step.hint }}</p>
            </div>
          </li>
        </ol>
        <div class="order-actions detail-actions">
          <CopyButton :text="detail.order_no" label="复制订单号" />
          <AppButton v-if="isPending(detail)" size="sm" variant="outline" :loading="busy === `check:${detail.id}`" :disabled="!!busy" @click="check(detail)">{{ isDialOrder(detail) ? '确认认领' : '已完成支付' }}</AppButton>
          <AppButton v-if="detail.pay_url && detail.status !== 'paid' && !isPseudoPayUrl(detail.pay_url)" size="sm" variant="ghost" :loading="busy === `url:${detail.id}`" :disabled="!!busy" @click="confirmRefresh(detail)">换链接</AppButton>
          <AppButton v-if="detail.status !== 'paid' && detail.status !== 'cancelled'" size="sm" variant="ghost" class="danger-action" :loading="busy === `cancel:${detail.id}`" :disabled="!!busy" @click="confirmCancel(detail)">取消订单</AppButton>
        </div>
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
            <div><dt>上游插件</dt><dd>{{ providerState.nameOf(detail.provider) }} <span class="mono faint">{{ detail.provider || 'kitesim' }}</span></dd></div>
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
import { computed, onMounted, reactive, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { useDialog, useMessage } from '@/feedback'
import AppButton from '@/components/AppButton.vue'
import AppModal from '@/components/AppModal.vue'
import CopyButton from '@/components/CopyButton.vue'
import Countdown from '@/components/Countdown.vue'
import DeskFilters from '@/components/admin/DeskFilters.vue'
import ProviderBadge from '@/components/admin/ProviderBadge.vue'
import ProviderFilter from '@/components/admin/ProviderFilter.vue'
import DeskState from '@/components/admin/DeskState.vue'
import ListSortBar from '@/components/admin/ListSortBar.vue'
import SortHeader from '@/components/admin/SortHeader.vue'
import { paymentHref } from '@/components/admin/paymentHref'
import { isDialOrder, isPseudoPayUrl } from '@/utils/dial'
import Icon from '@/components/Icon.vue'
import StatusTag from '@/components/StatusTag.vue'
import { apiGet, apiPost, ApiError } from '@/api/client'
import type { OrderCheckResult, OrderDetail, OrderRow, Paged, PayUrlResult } from '@/api/types'
import { csvFilename, downloadCsv } from '@/utils/csvExport'
import { expiryTimestamp } from '@/utils/expiry'
import { ORDER_STATUS_FILTERS, statusMeta } from '@/utils/labels'
import { formatAmount, formatPhone } from '@/utils/format'
import { appendUnique, hasNextPage, nextVisibleCount, RENDER_BATCH } from '@/utils/sortRows'
import { fullTime, shortTime } from '@/utils/time'
import { useListSort } from '@/utils/useListSort'
import { useProviders } from '@/composables/useProviders'
import { useQueryFilters } from '@/utils/useQueryFilters'

const message = useMessage()
const dialog = useDialog()
const rows = ref<OrderRow[]>([])
const total = ref(0)
const loading = ref(true)
const error = ref('')
const status = ref('')
const provider = ref('')
const providerState = useProviders()
useQueryFilters({ status, provider })
const busy = ref<string | null>(null)
const renewedLink = ref<{ orderNo: string; href: string } | null>(null)
const showDetail = ref(false)
const detailLoading = ref(false)
const detailError = ref('')
const detailOrderNo = ref('')
const detail = ref<OrderDetail | null>(null)
const detailUrl = computed(() => detail.value ? rowPaymentHref(detail.value) : undefined)
const selected = reactive(new Set<number>())
const bulkProgress = ref('')

function toggleSelect(id: number, on: boolean) {
  if (on) selected.add(id)
  else selected.delete(id)
}

const detailTimeline = computed(() => {
  const d = detail.value
  if (!d) return []
  const paid = d.status === 'paid'
  const dead = d.status === 'cancelled' || d.status === 'expired' || d.status === 'failed'
  return [
    { label: '订单创建', done: true, current: false, time: d.created_at ? fullTime(d.created_at) : '', hint: '' },
    {
      label: paid ? '支付完成' : dead ? statusMeta(d.status).label : '等待支付',
      done: paid || dead,
      current: !paid && !dead,
      time: d.paid_at ? fullTime(d.paid_at) : '',
      hint: !paid && !dead && d.expire_at ? `截止 ${fullTime(d.expire_at, 'upstream')}` : '',
    },
    {
      label: '号码生效',
      done: paid && Boolean(d.number),
      current: false,
      time: '',
      hint: paid ? (d.number ? formatPhone(d.number.phone_display) : '号码资料同步中') : '支付后自动生效',
    },
  ]
})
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

// 客户端排序只作用于已加载行；金额按行内展示值（渠道金额优先）比较，跨币种仅供参考。
const sort = useListSort(
  { phone: 'asc', status: 'asc', amount: 'desc', created: 'desc' },
  { phone: '号码', status: '状态', amount: '金额', created: '创建时间' },
)
const sortedRows = sort.sorted(rows, {
  phone: (o) => o.phone_number || o.order_no,
  status: (o) => statusMeta(o.status).label,
  amount: (o) => o.channel_amount ?? o.amount,
  created: (o) => expiryTimestamp(o.created_at),
})
const visibleCount = ref(RENDER_BATCH)
const visibleRows = computed(() => sortedRows.value.slice(0, visibleCount.value))
const loadedOrderNos = computed(() => sortedRows.value.map((o) => o.order_no).join('\n'))
const page = ref(1)
const loadingMore = ref(false)
const hasMore = computed(() => hasNextPage(rows.value.length, total.value))

function fetchPage(target: number) {
  return apiGet<Paged<OrderRow>>('/admin/orders', {
    page: target, size: 100, status: status.value || undefined, provider: provider.value || undefined,
  })
}

async function load() {
  const version = ++listVersion
  loading.value = true
  error.value = ''
  visibleCount.value = RENDER_BATCH
  try {
    const data = await fetchPage(1)
    if (listVersion !== version) return
    rows.value = data.items
    total.value = data.total
    page.value = data.page
    const updated = data.items.find((row) => row.order_no === renewedLink.value?.orderNo)
    if (updated && !rowPaymentHref(updated)) renewedLink.value = null
  } catch (err) {
    if (listVersion === version) error.value = err instanceof ApiError ? err.message : '加载订单失败'
  } finally {
    if (listVersion === version) loading.value = false
  }
}

async function loadMore() {
  if (loading.value || loadingMore.value || !hasMore.value) return
  const version = ++listVersion
  loadingMore.value = true
  try {
    const data = await fetchPage(page.value + 1)
    if (listVersion !== version) return
    rows.value = appendUnique(rows.value, data.items, (o) => o.id)
    total.value = data.total
    page.value = data.page
    visibleCount.value = nextVisibleCount(visibleCount.value, rows.value.length)
  } catch (err) {
    if (listVersion === version) message.error(err instanceof ApiError ? err.message : '加载更多订单失败')
  } finally {
    loadingMore.value = false
  }
}

function showMore() {
  visibleCount.value = nextVisibleCount(visibleCount.value, sortedRows.value.length)
}

function exportCsv() {
  // 不导出 pay_url：付款链接是凭据型数据，导出文件不应携带。
  downloadCsv(csvFilename('orders'),
    ['订单号', '上游插件', '号码', '状态', '订单金额', '币种', '渠道金额', '渠道币种', '创建时间', '截止时间', '支付时间', '账号 ID'],
    sortedRows.value.map((o) => [
      o.order_no, providerState.nameOf(o.provider), formatPhone(o.phone_number || ''), statusMeta(o.status).label,
      o.amount, o.currency, o.channel_amount, o.channel_currency,
      o.created_at, o.expire_at, o.paid_at, o.account_id,
    ]))
  message.success(`已导出已加载的 ${sortedRows.value.length} 笔订单`)
}

function setStatus(value: string) {
  if (value === status.value) return
  status.value = value
  rows.value = []
  selected.clear()
  void load()
}

function setProvider(value: string) {
  if (value === provider.value) return
  provider.value = value
  rows.value = []
  selected.clear()
  void load()
}

function clearFilters() {
  status.value = ''
  provider.value = ''
  rows.value = []
  selected.clear()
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

/** 操作后局部刷新：只 patch 本地行与打开中的详情，不整表重载丢滚动/选择。 */
function patchLocal(o: OrderRow, patch: Partial<OrderRow>) {
  const row = rows.value.find((item) => item.id === o.id)
  if (row) Object.assign(row, patch)
  if (detail.value?.id === o.id) Object.assign(detail.value, patch)
  if (patch.status && patch.status !== 'pending' && patch.status !== 'created') selected.delete(o.id)
}

async function check(o: OrderRow, quiet = false): Promise<boolean> {
  if (busy.value && !quiet) return false
  if (!quiet) busy.value = `check:${o.id}`
  try {
    const data = await apiPost<OrderCheckResult>(`/admin/orders/${o.order_no}/check`)
    if (renewedLink.value?.orderNo === o.order_no && data.status !== 'pending') renewedLink.value = null
    patchLocal(o, { status: data.status })
    if (detail.value?.id === o.id && data.number) detail.value.number = data.number
    if (!quiet) {
      if (data.status === 'paid') message.success('已确认支付，号码资料已更新')
      else message.warning(data.message || `当前状态：${statusMeta(data.status).label}`)
    }
    return true
  } catch (err) {
    if (!quiet) message.error(err instanceof ApiError ? err.message : '查询支付状态失败')
    return false
  } finally {
    if (!quiet) busy.value = null
  }
}

async function bulkCheck() {
  if (busy.value || !selected.size) return
  const targets = rows.value.filter((o) => selected.has(o.id) && isPending(o))
  busy.value = 'bulk'
  let ok = 0
  let paid = 0
  try {
    for (const [i, o] of targets.entries()) {
      bulkProgress.value = `查询中 ${i + 1}/${targets.length}`
      const before = o.status
      if (await check(o, true)) {
        ok++
        const row = rows.value.find((item) => item.id === o.id)
        if (row?.status === 'paid' && before !== 'paid') paid++
      }
    }
    message.success(`批量查询完成：成功 ${ok}/${targets.length}，新确认支付 ${paid} 笔`)
  } finally {
    bulkProgress.value = ''
    busy.value = null
  }
}

function confirmBulkCancel() {
  if (busy.value || !selected.size) return
  const targets = rows.value.filter((o) => selected.has(o.id) && o.status !== 'paid' && o.status !== 'cancelled')
  if (!targets.length) return
  dialog.warning({
    title: `批量取消 ${targets.length} 笔订单？`,
    content: `将取消：${targets.slice(0, 5).map((o) => o.order_no).join('、')}${targets.length > 5 ? ` 等 ${targets.length} 笔` : ''}。取消后不要再使用这些支付链接；已付款的订单不会被取消。`,
    positiveText: `取消 ${targets.length} 笔`,
    negativeText: '保留订单',
    onPositiveClick: () => { void bulkCancel(targets) },
  })
}

async function bulkCancel(targets: OrderRow[]) {
  if (busy.value) return
  busy.value = 'bulk'
  let ok = 0
  const failed: string[] = []
  try {
    for (const [i, o] of targets.entries()) {
      bulkProgress.value = `取消中 ${i + 1}/${targets.length}`
      if (await cancel(o, true)) ok++
      else failed.push(o.order_no)
    }
    if (failed.length) {
      // 失败的保留选中，方便重试或逐个处理。
      message.warning(`已取消 ${ok} 笔，失败 ${failed.length} 笔（${failed.slice(0, 3).join('、')}），失败项已保留选中`)
    } else message.success(`已批量取消 ${ok} 笔订单`)
  } finally {
    bulkProgress.value = ''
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
    patchLocal(o, { pay_url: data.pay_url, status: 'pending' })
    const href = paymentHref(data.pay_url)
    if (href) {
      renewedLink.value = { orderNo: o.order_no, href }
      message.success('新链接已生成，请从清单打开付款。')
    } else message.warning('新链接格式不安全，请从订单清单再试。')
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

async function cancel(o: OrderRow, quiet = false): Promise<boolean> {
  if (busy.value && !quiet) return false
  if (!quiet) busy.value = `cancel:${o.id}`
  const previous = o.status
  // 乐观更新：先标取消，失败回滚原状态。
  patchLocal(o, { status: 'cancelled' })
  try {
    await apiPost(`/admin/orders/${o.order_no}/cancel`)
    if (renewedLink.value?.orderNo === o.order_no) renewedLink.value = null
    if (!quiet) message.success('订单已取消')
    return true
  } catch (err) {
    patchLocal(o, { status: previous })
    if (isPending(o)) selected.add(o.id)
    if (!quiet) message.error(err instanceof ApiError ? err.message : '取消订单失败')
    return false
  } finally {
    if (!quiet) busy.value = null
  }
}

onMounted(() => { void providerState.load(); void load() })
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
.orders-filters { display: flex; flex-wrap: wrap; gap: 0 18px; }
.orders-filters, .order-count { padding-inline: var(--order-pad); }
.orders-filters { border-bottom: 1px solid var(--line); }
.order-count {
  display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 2px 12px;
  padding-block: 4px; font-size: var(--fs-12, 12px);
}
.order-tools { display: flex; align-items: center; flex-wrap: wrap; gap: 2px 6px; }
.sort-bar-wrap { display: none; padding: 8px var(--order-pad); border-bottom: 1px solid var(--line); }
.orders-more { display: flex; justify-content: center; padding: 12px var(--order-pad); border-top: 1px solid var(--line); }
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
.order-identity .provider-badge { margin-top: 4px; }
.detail-tags { display: inline-flex; flex-wrap: wrap; align-items: center; gap: 5px 8px; }
.order-amount { display: flex; flex-direction: column; }
.amount-label, .order-times > div > span:first-child { color: var(--ink-3); }
.order-actions { display: flex; align-items: center; gap: 6px 8px; flex-wrap: wrap; min-width: 0; }
.row-actions { grid-column: 1 / -1; }
.danger-action { color: var(--bad); }
.bulk-bar {
  display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 6px 14px;
  margin: 10px var(--order-pad); padding: 8px 12px;
  border: 1px solid var(--line-strong); border-radius: var(--r-md, 10px); background: var(--acc-soft);
  font-size: var(--fs-13, 13px);
}
.order-row.selected { background: var(--acc-soft); }
.order-identity { display: flex; align-items: flex-start; gap: 8px; min-width: 0; }
.order-check { display: inline-flex; align-items: center; min-height: 40px; padding-inline: 2px; cursor: pointer; }
.order-check input { width: 18px; height: 18px; accent-color: var(--acc); cursor: pointer; }
.order-timeline { display: grid; gap: 0; margin: 0; padding: 0; list-style: none; }
.order-timeline li { display: grid; grid-template-columns: 14px minmax(0, 1fr); gap: 10px; position: relative; padding-bottom: 12px; }
.order-timeline li:last-child { padding-bottom: 0; }
.order-timeline li::before {
  content: ''; position: absolute; left: 6px; top: 16px; bottom: 0; width: 2px; background: var(--line);
}
.order-timeline li:last-child::before { display: none; }
.order-timeline li.done::before { background: var(--ok); }
.timeline-dot {
  width: 14px; height: 14px; margin-top: 3px; border-radius: 50%; z-index: 1;
  border: 2px solid var(--line-strong); background: var(--surface);
}
.order-timeline li.done .timeline-dot { border-color: var(--ok); background: var(--ok); }
.order-timeline li.current .timeline-dot { border-color: var(--warn); background: var(--warn-soft); }
.order-timeline .secondary { font-size: var(--fs-12, 12px); }
.detail-actions { border-block: 1px solid var(--line); padding-block: 8px; }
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
  .sort-bar-wrap { display: block; }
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

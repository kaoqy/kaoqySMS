<template>
  <div class="sd-page site-order-desk">
    <!-- @vue-generic {import('@/api/siteTypes').SiteOrder} -->
    <DeskList label="站点兑换订单" path="/admin/site-orders" :params="filters">
      <template #toolbar="{ busy, reload }">
        <header class="sd-toolbar">
          <div>
            <p class="eyebrow accent">SITE REDEMPTION LEDGER</p>
            <h2 class="section-title">站点兑换流水</h2>
            <p class="sd-note">记录站点用户用码兑换的号码，与上游支付订单分开。号码和兑换码均保持脱敏。</p>
          </div>
          <AppButton size="sm" variant="outline" :loading="busy" @click="reload">
            <template #icon><Icon name="refresh" :size="15" /></template>刷新记录
          </AppButton>
        </header>
        <form class="order-search" @submit.prevent="applySearch(reload)">
          <div class="field search-field">
            <label for="site-orders-search" class="field-label">用户名或兑换码片段</label>
            <AppInput v-model="draft" input-id="site-orders-search" type="search" icon="search"
              described-by="site-orders-search-hint" placeholder="例如用户名，或 ABCD******WXYZ" :maxlength="64" @paste="maskPaste" />
          </div>
          <div class="sd-actions search-actions">
            <AppButton type="submit" variant="primary">搜索</AppButton>
            <AppButton v-if="draft || query" variant="ghost" @click="clearSearch">清除</AppButton>
          </div>
          <p id="site-orders-search-hint" class="sd-note">可搜索前四位、后四位或列表中的脱敏值。粘贴完整兑换码时，会先脱敏再查找。</p>
        </form>
      </template>
      <template #default="{ items }">
        <div class="order-tools">
          <ListSortBar :options="sort.options.value" :state="sort.state.value" note="本页排序" @pick="sort.pick" @flip="sort.flip" />
          <AppButton size="sm" variant="ghost" @click="exportCsv(items)">导出本页 CSV</AppButton>
        </div>
        <!-- 本地 ledger（与共享 RedemptionLedger 同构）：后台行需可点开详情，共享组件无此入口。 -->
        <div class="card sd-ledger redemption-lines">
          <div class="sd-ledger-head" aria-hidden="true"><span>兑换单 / 用户</span><span>号码（脱敏）</span><span>兑换码（脱敏）</span><span>时间（本机时间）</span></div>
          <ul role="list">
            <li v-for="row in sortedItems(items)" :key="row.id" class="sd-ledger-row">
              <div class="sd-cell sd-primary-cell">
                <span class="sd-cell-label">兑换单号</span>
                <button type="button" class="order-link mono" aria-haspopup="dialog" :aria-label="`查看兑换订单 ${row.order_no} 详情`" @click="openDetail(row)">
                  {{ row.order_no }} <Icon name="chevronRight" :size="14" />
                </button>
                <span class="pill" :class="row.kind === 'renew' ? 'info' : 'mute'">
                  {{ row.kind === 'renew' ? `续期 +${row.days ?? '—'} 天` : '首次兑换' }}
                </span>
                <span class="sd-note">用户：{{ row.username }}</span>
              </div>
              <div class="sd-cell"><span class="sd-cell-label">号码（脱敏）</span><span class="mono">{{ formatPhone(row.phone_masked ?? '') || '—' }}</span></div>
              <div class="sd-cell"><span class="sd-cell-label">兑换码（脱敏）</span><span class="mono">{{ row.code_masked || '—' }}</span></div>
              <div class="sd-cell redemption-dates">
                <span class="sd-cell-label">时间（本机时间）</span>
                <span>兑换 <time v-if="row.created_at" class="mono" :datetime="row.created_at">{{ dateTime(row.created_at) }}</time><span v-else>—</span></span>
                <span class="sd-note">使用期至 <time v-if="row.expire_at" class="mono" :datetime="row.expire_at">{{ dateTime(row.expire_at, 'upstream') }}</time><span v-else>长期</span></span>
              </div>
            </li>
          </ul>
        </div>
      </template>
      <template #empty>
        <EmptyState :title="query ? '没有匹配的兑换订单' : '尚无站点兑换订单'" :icon="query ? 'search' : 'receipt'"
          :hint="query ? '检查用户名或兑换码片段，或清除搜索查看全部。' : '用户成功兑换号码后，这里会出现兑换流水。'">
          <template v-if="query" #action><AppButton variant="outline" size="sm" @click="clearSearch">查看全部</AppButton></template>
        </EmptyState>
      </template>
    </DeskList>

    <AppModal v-model="showDetail" title="站点兑换订单详情" :subtitle="detail?.order_no" wide>
      <div v-if="detail" class="detail">
        <header class="detail-title">
          <div>
            <p class="eyebrow">SITE REDEMPTION</p>
            <h2 class="mono">{{ detail.order_no }}</h2>
          </div>
          <span class="pill" :class="detail.kind === 'renew' ? 'info' : 'mute'">
            {{ detail.kind === 'renew' ? `续期 +${detail.days ?? '—'} 天` : '首次兑换' }}
          </span>
        </header>
        <div class="sd-actions detail-actions">
          <CopyButton :text="detail.order_no" label="复制兑换单号" />
        </div>
        <dl class="detail-fields">
          <div><dt>用户</dt><dd>
            <RouterLink :to="{ path: '/admin/site-users', query: { q: detail.username } }" class="text-link" @click="showDetail = false">{{ detail.username }}</RouterLink>
          </dd></div>
          <div><dt>号码（脱敏）</dt><dd>
            <RouterLink v-if="detail.number_id" :to="`/admin/numbers/${detail.number_id}`" class="mono text-link" @click="showDetail = false">{{ formatPhone(detail.phone_masked ?? '') || `号码 #${detail.number_id}` }}</RouterLink>
            <span v-else class="mono">{{ formatPhone(detail.phone_masked ?? '') || '—' }}</span>
          </dd></div>
          <div><dt>兑换码（脱敏）</dt><dd class="mono">{{ detail.code_masked || '—' }}</dd></div>
          <div><dt>兑换时间</dt><dd class="mono">{{ detail.created_at ? dateTime(detail.created_at) : '—' }}</dd></div>
          <div><dt>使用期至</dt><dd class="mono">{{ detail.expire_at ? dateTime(detail.expire_at, 'upstream') : '长期' }}</dd></div>
        </dl>
      </div>
      <template #footer><AppButton variant="ghost" @click="showDetail = false">关闭</AppButton></template>
    </AppModal>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { useMessage } from '@/feedback'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import AppModal from '@/components/AppModal.vue'
import CopyButton from '@/components/CopyButton.vue'
import EmptyState from '@/components/EmptyState.vue'
import Icon from '@/components/Icon.vue'
import ListSortBar from '@/components/admin/ListSortBar.vue'
import DeskList from '@/components/siteDesk/DeskList.vue'
import type { SiteOrder } from '@/api/siteTypes'
import { csvFilename, downloadCsv } from '@/utils/csvExport'
import { expiryTimestamp } from '@/utils/expiry'
import { formatPhone } from '@/utils/format'
import { dateTime } from '@/utils/time'
import { useListSort } from '@/utils/useListSort'

const message = useMessage()
const draft = ref('')
// q 不同步 URL：搜索词可能是脱敏兑换码片段，不进浏览器历史。
const query = ref('')
const showDetail = ref(false)
const detail = ref<SiteOrder | null>(null)
function openDetail(row: SiteOrder) {
  detail.value = row
  showDetail.value = true
}
// Never send a full redeem secret in a GET URL. Match the server's displayed mask.
const filters = computed(() => ({ q: query.value || undefined }))
function maskVoucher(value: string) {
  const normalized = value.trim().replace(/[-\s]/g, '').toUpperCase()
  return /^[A-Z2-7]{20}$/.test(normalized) ? `${normalized.slice(0, 4)}******${normalized.slice(-4)}` : value
}
function maskPaste(event: ClipboardEvent) {
  const text = event.clipboardData?.getData('text/plain') ?? ''
  const masked = maskVoucher(text)
  if (masked !== text) { event.preventDefault(); draft.value = masked }
}
function applySearch(reload: () => void) {
  const text = maskVoucher(draft.value).trim()
  draft.value = text
  if (query.value === text) reload()
  else query.value = text
}
function clearSearch() {
  draft.value = ''
  query.value = ''
  document.getElementById('site-orders-search')?.focus()
}

// DeskList 服务端分页（20/页）：排序只作用于本页，排序条已标注范围。
const sort = useListSort(
  { created: 'desc', expire: 'asc', username: 'asc', days: 'desc' },
  { created: '兑换时间', expire: '使用期至', username: '用户名', days: '续期天数' },
)
function sortedItems(items: SiteOrder[]) {
  return sort.sortArray(items, {
    created: (row) => expiryTimestamp(row.created_at),
    expire: (row) => expiryTimestamp(row.expire_at),
    username: (row) => row.username,
    days: (row) => row.days,
  })
}
function exportCsv(items: SiteOrder[]) {
  // 号码与兑换码保持脱敏，与列表展示一致。
  const rows = sortedItems(items)
  downloadCsv(csvFilename('site-orders'),
    ['兑换单号', '用户', '类型', '续期天数', '号码（脱敏）', '兑换码（脱敏）', '兑换时间', '使用期至'],
    rows.map((row) => [
      row.order_no, row.username, row.kind === 'renew' ? '续期' : '首次兑换', row.days,
      row.phone_masked, row.code_masked, row.created_at, row.expire_at,
    ]))
  message.success(`已导出本页 ${rows.length} 笔站点兑换订单`)
}
</script>

<style scoped>
.site-order-desk h2 { margin: 3px 0 5px; }
.redemption-lines { --sd-columns: minmax(0, 1.35fr) minmax(0, 1.03fr) minmax(0, .9fr) minmax(0, 1.45fr); }
.order-link {
  display: inline-flex; align-items: center; gap: 4px; min-height: 40px; max-width: 100%;
  border: 0; padding: 0; background: none; color: var(--acc); cursor: pointer;
  text-align: start; font-weight: 700; font-size: var(--fs-15, 15px); line-height: 1.25; overflow-wrap: anywhere;
}
.order-link:hover { text-decoration: underline; text-underline-offset: 3px; }
.order-link svg { flex: none; }
.detail { display: grid; gap: 16px; min-width: 0; overflow-wrap: anywhere; }
.detail-title { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px 14px; flex-wrap: wrap; }
.detail-title h2 { font-size: var(--fs-21, 21px); margin: 3px 0; }
.detail-actions { border-block: 1px solid var(--line); padding-block: 8px; }
.detail-fields { display: grid; gap: 6px; margin: 0; }
.detail-fields > div { display: grid; grid-template-columns: minmax(0, 8em) minmax(0, 1fr); align-items: baseline; gap: 8px; }
.detail-fields dt { color: var(--ink-3); }
.detail-fields dd { min-width: 0; margin: 0; }
.text-link { color: var(--acc); text-decoration: underline; text-underline-offset: 3px; display: inline-flex; align-items: center; min-height: 40px; }
@container (max-width: 690px) { .redemption-dates { grid-column: 1 / -1; } }
/* 兑换单号较长（SD-+20 位），平板宽度下四列会逐字断行；提前切到两列卡片。 */
@container (max-width: 820px) {
  .redemption-lines .sd-ledger-head { display: none; }
  .redemption-lines .sd-ledger-row { grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: start; }
  .redemption-lines .sd-ledger-row:first-child { border-top: 0; }
  .redemption-lines .sd-primary-cell, .redemption-lines .redemption-dates { grid-column: 1 / -1; }
  .redemption-lines .sd-cell-label { position: static; width: auto; height: auto; overflow: visible; clip-path: none; }
}
@media (pointer: coarse) { .order-link { min-height: 44px; } }
.order-search {
  display: flex; flex-wrap: wrap; align-items: end; gap: 8px 10px;
  padding-block: var(--sp-3); border-block: 1px solid var(--line);
}
.search-field { flex: 1 1 240px; max-width: 400px; }
.order-tools { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 2px 10px; }
.order-search > p { flex-basis: 100%; }
@media (max-width: 460px) {
  .search-field { flex-basis: 100%; }
  .search-actions { width: 100%; }
}
</style>

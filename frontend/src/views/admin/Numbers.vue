<template>
  <div class="number-registry">
    <section class="registry-sheet" aria-labelledby="number-registry-title" :aria-busy="loading">
      <header class="registry-head">
        <div>
          <p class="eyebrow">NUMBER REGISTRY</p>
          <h2 id="number-registry-title" class="section-title">号码清单</h2>
        </div>
        <div class="registry-actions">
          <AppButton size="sm" variant="outline" :loading="loading" @click="load">
            <template #icon><Icon name="refresh" :size="15" /></template>
            刷新
          </AppButton>
          <RouterLink to="/admin/orders/new" class="btn btn-primary btn-sm">
            <Icon name="plus" :size="15" /> 选号下单
          </RouterLink>
        </div>
      </header>
      <div class="registry-filters">
        <DeskFilters :model-value="status" :options="NUMBER_STATUS_FILTERS" label="按号码状态筛选" @update:model-value="setStatus" />
        <DeskFilters :model-value="owner" :options="OWNER_FILTERS" label="按归属筛选" @update:model-value="setOwner" />
        <ProviderFilter :model-value="provider" :providers="providerState.providers.value" @update:model-value="setProvider" />
        <div class="public-filter">
          <AppSwitch v-model="renewalOnly" ariaLabel="仅显示需要真实续费的号码" @update:model-value="applyFilters" />
          <span>待真实续费</span>
        </div>
        <div class="public-filter">
          <AppSwitch v-model="publicOnly" ariaLabel="仅显示公开号码" @update:model-value="applyFilters" />
          <span>仅看公开</span>
        </div>
      </div>
      <div v-if="!error && (!loading || numbers.length)" class="registry-count">
        <p class="faint" role="status">
          显示 <strong class="mono">{{ visibleNumbers.length }}</strong> / 已加载 <strong class="mono">{{ numbers.length }}</strong> / 共 <strong class="mono">{{ total }}</strong> 个号码
          <template v-if="sort.state.value.key"> · 已加载内排序</template>
        </p>
        <div class="registry-tools">
          <AppButton v-if="hasFilters" size="sm" variant="ghost" @click="clearFilters">清除筛选</AppButton>
          <CopyButton :text="loadedPhones" label="复制已加载号码" />
          <AppButton size="sm" variant="ghost" :disabled="!numbers.length" @click="exportCsv">导出已加载 CSV</AppButton>
        </div>
      </div>

      <DeskState v-if="error" kind="error" title="无法读取号码清单" :hint="error">
        <template #action><AppButton size="sm" variant="outline" @click="load">重试</AppButton></template>
      </DeskState>
      <DeskState v-else-if="loading && !numbers.length" kind="loading" icon="clock" title="正在加载号码…" />
      <DeskState
        v-else-if="!numbers.length"
        :icon="hasFilters ? 'search' : 'phone'"
        :title="hasFilters ? '没有匹配的号码' : '尚无号码'"
        :hint="hasFilters ? '可以清除筛选，回到完整清单。' : '下单并确认支付后，号码会出现在此清单。'"
      >
        <template v-if="hasFilters" #action>
          <AppButton size="sm" variant="outline" @click="clearFilters">清除筛选</AppButton>
        </template>
      </DeskState>

      <template v-if="numbers.length">
        <div class="sort-bar-wrap">
          <ListSortBar :options="sort.options.value" :state="sort.state.value" note="已加载内排序" @pick="sort.pick" @flip="sort.flip" />
        </div>
        <div class="number-columns eyebrow">
          <SortHeader label="号码 / 归属" sort-key="phone" :state="sort.state.value" @toggle="sort.toggle" />
          <SortHeader label="上游服务期" sort-key="expire" :state="sort.state.value" @toggle="sort.toggle" />
          <SortHeader label="用户使用期" sort-key="userExpire" :state="sort.state.value" @toggle="sort.toggle" />
          <SortHeader label="短信" sort-key="sms" :state="sort.state.value" @toggle="sort.toggle" />
          <SortHeader label="前台公开" sort-key="public" :state="sort.state.value" @toggle="sort.toggle" />
        </div>
        <section v-for="group in visibleGroups" :key="group.providerId" class="number-group"
          :aria-label="`上游 ${group.name} 的号码`">
          <header class="number-group-head">
            <ProviderBadge :provider="group.providerId" :name="group.name" />
            <strong>{{ group.name }}</strong>
            <span v-if="group.enabled === false" class="pill mute">已停用</span>
            <span class="faint">已显示 {{ group.items.length }}<template v-if="loadedGroupCount(group.providerId) !== group.items.length"> / 已加载 {{ loadedGroupCount(group.providerId) }}</template> 个号码</span>
          </header>
        <ul class="number-list" role="list">
          <li v-for="n in group.items" :key="n.id" class="number-row cv-row" :class="{ expiring: n.expiring_soon }">
            <div class="number-identity">
              <div class="identity-line">
                <strong class="number-value mono">{{ formatPhone(n.phone_number, n.phone_display) }}</strong>
                <ProviderBadge :provider="n.provider" :name="providerState.nameOf(n.provider)" />
                <StatusTag :status="n.status" />
                <span v-if="n.needs_upstream_renewal" class="pill warn">待真实续费</span>
                <span v-else-if="n.upstream_expiring && n.owner_user_id" class="pill info">上游即将到期</span>
              </div>
              <p class="faint secondary">
                <span class="mono">{{ n.country_code }}</span> · 号码 ID <span class="mono">#{{ n.id }}</span> · 账号 <span class="mono">#{{ n.account_id }}</span><template v-if="n.label"> · {{ n.label }}</template>
              </p>
              <p v-if="n.owner_user_id" class="faint secondary">
                用户：<strong class="mono">{{ n.owner_username || `#${n.owner_user_id}` }}</strong>
              </p>
            </div>
            <div class="number-expiry">
              <span class="cell-label">{{ isDialProvider(n.provider) ? '真实到期' : '上游服务期' }}</span>
              <span v-if="isDialProvider(n.provider)" class="pill" :class="dialExpiryInfo(n.expire_at, nowMs, n.days_left).tone">{{ dialExpiryInfo(n.expire_at, nowMs, n.days_left).text }}</span>
              <DaysLeft v-else :days-left="n.days_left" :expire-at="n.expire_at" :remaining-seconds="n.remaining_seconds" :expired="n.expired" :expiring-soon="n.expiring_soon" />
              <time v-if="n.expire_at" :datetime="n.expire_at" class="faint mono secondary" :title="fullTime(n.expire_at, 'upstream')">{{ shortTime(n.expire_at, 'upstream') }} 到期</time>
            </div>
            <div class="number-user-expiry">
              <span class="cell-label">用户使用期</span>
              <template v-if="n.owner_user_id">
                <DaysLeft :days-left="n.user_days_left" :expire-at="n.user_expire_at" :remaining-seconds="n.user_remaining_seconds" :expired="n.user_expired" />
                <time v-if="n.user_expire_at" :datetime="n.user_expire_at" class="faint mono secondary" :title="fullTime(n.user_expire_at, 'upstream')">{{ shortTime(n.user_expire_at, 'upstream') }}</time>
                <span v-else class="faint secondary">未设置</span>
              </template>
              <span v-else class="faint secondary">未分配</span>
            </div>
            <div class="number-sms">
              <span class="cell-label">短信</span>
              <span><strong class="mono">{{ n.sms_count }}</strong> 条</span>
              <span v-if="normalizeQuota(n.sms_send_quota)" class="faint secondary">发短信剩余 <strong class="mono">{{ normalizeQuota(n.sms_send_quota)?.remaining }}</strong>/{{ normalizeQuota(n.sms_send_quota)?.limit }}</span>
              <time v-if="n.last_sms_at" :datetime="n.last_sms_at" class="faint secondary" :title="fullTime(n.last_sms_at)">{{ relativeTime(n.last_sms_at) }}</time>
              <span v-else class="faint secondary">暂无短信</span>
            </div>
            <div class="number-public">
              <span class="cell-label">前台公开</span>
              <span v-if="n.owner_user_id != null" class="faint secondary">已兑换 · 私有</span>
              <NumberVisibility :model-value="n.is_public" :phone="formatPhone(n.phone_number, n.phone_display)" :available="n.status === 'active' && n.owner_user_id == null" :disabled="loading || toggling !== null" @update:model-value="(value) => toggle(n, value)" />
              <span class="faint secondary poll-count">查询 <strong class="mono">{{ n.poll_count || 0 }}</strong> 次</span>
            </div>
            <p v-if="n.needs_upstream_renewal" class="row-error row-warning">
              <Icon name="alert" :size="15" /> <span>{{ n.renewal_hint }}</span>
            </p>
            <p v-else-if="n.upstream_hint" class="row-error row-warning">
              <Icon name="clock" :size="15" /> <span>{{ n.upstream_hint }}</span>
            </p>
            <p v-if="n.last_error" class="row-error">
              <Icon name="alert" :size="15" /> <span>最近错误：{{ n.last_error }}</span>
            </p>
            <div class="number-actions">
              <RouterLink :to="`/admin/numbers/${n.id}`" class="btn btn-outline btn-sm" :aria-label="`查看 ${formatPhone(n.phone_number, n.phone_display)} 的短信`">看短信</RouterLink>
              <AppButton size="sm" variant="ghost" :disabled="!n.renewable" :title="n.renewable ? '延长有效期' : '此号码暂不可续费'" :aria-label="`续费 ${formatPhone(n.phone_number, n.phone_display)}`" @click="openRenew(n)">
                <template #icon><Icon name="sync" :size="14" /></template>
                续费
              </AppButton>
              <CopyButton :text="n.phone_number" label="复制号码" />
              <a v-if="n.is_public && n.status === 'active' && n.public_slug" class="btn btn-ghost btn-sm" :href="`/n/${n.public_slug}`" target="_blank" rel="noopener noreferrer">
                前台 <Icon name="external" :size="13" />
              </a>
            </div>
          </li>
        </ul>
        </section>
        <div v-if="visibleNumbers.length < sortedNumbers.length || hasMore" class="registry-more">
          <AppButton v-if="visibleNumbers.length < sortedNumbers.length" size="sm" variant="outline" @click="showMore">
            显示更多（已显示 {{ visibleNumbers.length }} / 已加载 {{ numbers.length }}）
          </AppButton>
          <AppButton v-else size="sm" variant="outline" :loading="loadingMore" :disabled="loading" @click="loadMore">
            加载更多号码（已加载 {{ numbers.length }} / 共 {{ total }}）
          </AppButton>
        </div>
      </template>
    </section>

    <RenewDialog
      v-model="showRenew"
      :number-id="renewTarget?.id ?? null"
      :phone-display="renewTarget?.phone_display ?? ''"
      :country-code="renewTarget?.country_code ?? ''"
      :expire-at="renewTarget?.expire_at ?? null"
      @paid="load"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { useMessage } from '@/feedback'
import { useLatest } from '@/utils/useLatest'
import { useQueryFilters } from '@/utils/useQueryFilters'
import AppButton from '@/components/AppButton.vue'
import AppSwitch from '@/components/AppSwitch.vue'
import CopyButton from '@/components/CopyButton.vue'
import DaysLeft from '@/components/DaysLeft.vue'
import DeskFilters from '@/components/admin/DeskFilters.vue'
import ProviderBadge from '@/components/admin/ProviderBadge.vue'
import ProviderFilter from '@/components/admin/ProviderFilter.vue'
import DeskState from '@/components/admin/DeskState.vue'
import ListSortBar from '@/components/admin/ListSortBar.vue'
import SortHeader from '@/components/admin/SortHeader.vue'
import NumberVisibility from '@/components/admin/NumberVisibility.vue'
import Icon from '@/components/Icon.vue'
import RenewDialog from '@/components/RenewDialog.vue'
import StatusTag from '@/components/StatusTag.vue'
import { apiGet, apiPatch, ApiError } from '@/api/client'
import type { AdminNumber, Paged } from '@/api/types'
import { csvFilename, downloadCsv } from '@/utils/csvExport'
import { expiryTimestamp } from '@/utils/expiry'
import { formatPhone } from '@/utils/format'
import { NUMBER_STATUS_FILTERS, statusMeta } from '@/utils/labels'
import { appendUnique, hasNextPage, nextVisibleCount, RENDER_BATCH } from '@/utils/sortRows'
import { useListSort } from '@/utils/useListSort'
import { useProviders } from '@/composables/useProviders'
import { groupByProvider } from '@/utils/providers'
import { dialExpiryInfo, isDialProvider, normalizeQuota } from '@/utils/dial'

const OWNER_FILTERS = [
  { label: '全部归属', value: '' },
  { label: '已分配', value: 'owned' },
  { label: '未分配', value: 'free' },
] as const
import { fullTime, relativeTime, shortTime } from '@/utils/time'

const route = useRoute()
const nowMs = Date.now()
const message = useMessage()
const numbers = ref<AdminNumber[]>([])
const total = ref(0)
const error = ref('')
const status = ref('')
const owner = ref('')
const provider = ref('')
const providerState = useProviders()
const publicOnly = ref(false)
const renewalOnly = ref(route.query.renewal === '1')
const toggling = ref<number | null>(null)
const hasFilters = computed(() => !!status.value || !!owner.value || !!provider.value || publicOnly.value || renewalOnly.value)
const showRenew = ref(false)
const renewTarget = ref<AdminNumber | null>(null)
const { loading, run } = useLatest(true)
useQueryFilters({ status, owner, provider, public: publicOnly, renewal: renewalOnly })

// 客户端排序只作用于已加载行；到期类默认升序（最近到期在前），短信默认降序。
const sort = useListSort(
  { phone: 'asc', expire: 'asc', userExpire: 'asc', sms: 'desc', public: 'desc' },
  { phone: '号码', expire: '上游服务期', userExpire: '用户使用期', sms: '短信数', public: '前台公开' },
)
const sortedNumbers = sort.sorted(numbers, {
  phone: (n) => n.phone_number,
  expire: (n) => expiryTimestamp(n.expire_at),
  userExpire: (n) => expiryTimestamp(n.user_expire_at),
  sms: (n) => n.sms_count,
  public: (n) => n.is_public,
})
const visibleCount = ref(RENDER_BATCH)
const visibleNumbers = computed(() => sortedNumbers.value.slice(0, visibleCount.value))
// 按上游分组展示：组序按插件声明，组内保持当前排序；筛选单插件时仍保留组头。
const visibleGroups = computed(() => groupByProvider(visibleNumbers.value, providerState.providers.value))
const loadedGroups = computed(() => groupByProvider(numbers.value, providerState.providers.value))
function loadedGroupCount(providerId: string) {
  return loadedGroups.value.find((group) => group.providerId === providerId)?.items.length ?? 0
}
const loadedPhones = computed(() => sortedNumbers.value.map((n) => n.phone_number).join('\n'))

const page = ref(1)
const loadingMore = ref(false)
const hasMore = computed(() => hasNextPage(numbers.value.length, total.value))

function fetchPage(target: number, signal: AbortSignal) {
  return apiGet<Paged<AdminNumber>>('/admin/numbers', {
    page: target,
    size: 100,
    status: status.value || undefined,
    public: publicOnly.value ? true : undefined,
    owner: owner.value || undefined,
    provider: provider.value || undefined,
    renewal: renewalOnly.value ? true : undefined,
  }, { signal })
}

async function load() {
  error.value = ''
  visibleCount.value = RENDER_BATCH
  await run(async (signal) => {
    const data = await fetchPage(1, signal)
    numbers.value = data.items
    total.value = data.total
    page.value = data.page
  }, (err) => { error.value = err instanceof ApiError ? err.message : '加载号码失败' })
}

async function loadMore() {
  if (loading.value || loadingMore.value || !hasMore.value) return
  loadingMore.value = true
  await run(async (signal) => {
    const data = await fetchPage(page.value + 1, signal)
    numbers.value = appendUnique(numbers.value, data.items, (n) => n.id)
    total.value = data.total
    page.value = data.page
    visibleCount.value = nextVisibleCount(visibleCount.value, numbers.value.length)
  }, (err) => { message.error(err instanceof ApiError ? err.message : '加载更多号码失败') })
  loadingMore.value = false
}

function showMore() {
  visibleCount.value = nextVisibleCount(visibleCount.value, sortedNumbers.value.length)
}

function exportCsv() {
  downloadCsv(csvFilename('numbers'),
    ['号码', '上游插件', '国家 / 地区', '状态', '归属用户', '上游到期', '用户使用期至', '短信数', '前台公开', '号码 ID', '账号 ID'],
    sortedNumbers.value.map((n) => [
      formatPhone(n.phone_number, n.phone_display), providerState.nameOf(n.provider),
      n.country_code, statusMeta(n.status).label,
      n.owner_username || (n.owner_user_id ? `#${n.owner_user_id}` : ''),
      n.expire_at, n.user_expire_at ?? null, n.sms_count, n.is_public ? '是' : '否', n.id, n.account_id,
    ]))
  message.success(`已导出已加载的 ${sortedNumbers.value.length} 个号码`)
}

function applyFilters() {
  numbers.value = []
  void load()
}

function setStatus(value: string) {
  if (value === status.value) return
  status.value = value
  applyFilters()
}

function setOwner(value: string) {
  if (value === owner.value) return
  owner.value = value
  applyFilters()
}

function setProvider(value: string) {
  if (value === provider.value) return
  provider.value = value
  applyFilters()
}

function clearFilters() {
  status.value = ''
  owner.value = ''
  provider.value = ''
  publicOnly.value = false
  renewalOnly.value = false
  applyFilters()
}

async function toggle(n: AdminNumber, value: boolean, withUndo = true) {
  if (toggling.value !== null || loading.value) return
  const row = numbers.value.find((item) => item.id === n.id)
  const previous = row?.is_public ?? n.is_public
  // 乐观更新：开关立刻响应，失败回滚到原状态。
  if (row) row.is_public = value
  toggling.value = n.id
  try {
    const data = await apiPatch<AdminNumber>(`/admin/numbers/${n.id}`, { is_public: value })
    if (row) row.is_public = data.is_public
    const text = data.is_public ? '已公开到前台' : '已取消公开'
    if (withUndo) {
      message.undo(text, async () => {
        await toggle({ ...n, is_public: data.is_public }, previous, false)
      })
    } else message.success(text)
    // 「仅看公开」下取消公开不立刻移除行：给撤销留机会，下次刷新自然消失。
  } catch (err) {
    if (row) row.is_public = previous
    message.error(err instanceof ApiError ? err.message : '无法修改公开状态')
  } finally {
    toggling.value = null
  }
}

function openRenew(n: AdminNumber) {
  renewTarget.value = n
  showRenew.value = true
}

onMounted(() => { void providerState.load(); void load() })
</script>

<style scoped>
.number-registry { container-type: inline-size; min-width: 0; }
.registry-sheet {
  --ledger-cols: minmax(0, 2fr) minmax(0, 1.05fr) minmax(0, 1.05fr) minmax(0, .62fr) minmax(0, .9fr);
  --ledger-pad: clamp(14px, 2.3vw, 24px);
  min-width: 0;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--r-lg, 12px);
}
.registry-head, .registry-filters {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 4px 16px;
  padding: 0 var(--ledger-pad);
  border-bottom: 1px solid var(--line);
}
.registry-head { padding-block: 15px; }
.registry-head h2 { margin-top: 3px; }
.registry-actions, .number-actions, .identity-line, .public-filter {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 8px;
  min-width: 0;
}
.public-filter { min-height: 44px; font-size: var(--fs-13, 13px); }
.registry-count {
  display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 2px 12px;
  padding: 4px var(--ledger-pad); font-size: var(--fs-12, 12px);
}
.registry-tools { display: flex; align-items: center; flex-wrap: wrap; gap: 2px 6px; }
.sort-bar-wrap { display: none; padding: 8px var(--ledger-pad); border-bottom: 1px solid var(--line); }
.registry-more { display: flex; justify-content: center; padding: 12px var(--ledger-pad); border-top: 1px solid var(--line); }
.number-columns, .number-row {
  display: grid;
  grid-template-columns: var(--ledger-cols);
  align-items: start;
  gap: 8px 14px;
  padding-inline: var(--ledger-pad);
}
.number-columns {
  padding-block: 8px;
  background: var(--bg);
  border-block: 1px solid var(--line);
}
.number-group-head {
  display: flex; flex-wrap: wrap; align-items: center; gap: 5px 9px;
  padding: 9px var(--ledger-pad); background: var(--bg); border-top: 1px solid var(--line);
  font-size: var(--fs-13, 13px);
}
.number-group-head .faint { font-size: var(--fs-12, 12px); }
.number-row { padding-block: 13px; overflow-wrap: anywhere; }
.number-row + .number-row { border-top: 1px solid var(--line); }
.number-row.expiring { border-inline-start: 2px solid var(--warn); padding-inline-start: calc(var(--ledger-pad) - 2px); }
.number-identity, .number-expiry, .number-user-expiry, .number-sms, .number-public { min-width: 0; }
.number-value {
  color: var(--ink-1);
  font-size: var(--fs-16, 16px);
  font-weight: 700;
  line-height: 1.3;
}
.secondary { display: block; margin-top: 3px; font-size: var(--fs-12, 12px); }
.poll-count { font-size: var(--fs-11, 11px); }
.cell-label {
  display: block;
  width: 1px;
  height: 1px;
  position: absolute;
  overflow: hidden;
  clip-path: inset(50%);
}
.row-error, .number-actions { grid-column: 1 / -1; }
.row-error {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  color: var(--bad);
  font-size: var(--fs-13, 13px);
}
.row-error > svg { flex: none; margin-top: 2px; }
.row-warning { color: var(--warn); }
.number-actions { padding-top: 3px; }

@container (max-width: 700px) {
  .registry-sheet { --ledger-cols: repeat(2, minmax(0, 1fr)); border: 0; background: transparent; }
  .registry-head, .registry-filters, .registry-count, .sort-bar-wrap {
    border: 1px solid var(--line); border-radius: 16px; background: var(--surface); box-shadow: var(--sh-1);
  }
  .registry-head { padding: 14px; margin-bottom: 10px; }
  .registry-actions { width: 100%; }
  .registry-actions > * { flex: 1 1 0; min-height: 44px; justify-content: center; }
  .registry-filters { padding: 10px 12px; margin-bottom: 10px; gap: 8px 14px; }
  .registry-count { padding: 9px 12px; margin-bottom: 10px; }
  .registry-tools { width: 100%; }
  .registry-tools > * { flex: 1 1 auto; min-height: 40px; justify-content: center; }
  .sort-bar-wrap { display: block; padding: 9px 12px; margin-bottom: 12px; }
  .number-columns { display: none; }
  .number-group { margin-bottom: 14px; }
  .number-group-head {
    padding: 10px 13px; margin-bottom: 9px; border: 1px solid var(--line); border-radius: 14px;
    background: var(--muted-surface);
  }
  .number-list { display: grid; gap: 12px; border: 0; }
  .number-row {
    grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 13px 10px; padding: 16px;
    border: 1px solid var(--line); border-radius: 18px; background:
      radial-gradient(340px 150px at 100% -25%, var(--acc-soft), transparent 62%), var(--surface);
    box-shadow: var(--sh-1);
  }
  .number-row + .number-row { border-top: 1px solid var(--line); }
  .number-row.expiring { border-inline-start: 3px solid var(--warn); padding-inline-start: 14px; }
  .number-identity { grid-column: 1 / -1; padding-bottom: 12px; border-bottom: 1px solid var(--line); }
  .number-value { font-size: clamp(1.18rem, 5.6vw, 1.45rem); letter-spacing: -.03em; }
  .identity-line { gap: 7px; }
  .number-expiry, .number-user-expiry, .number-sms, .number-public {
    display: grid; align-content: start; gap: 4px; min-width: 0; padding: 10px;
    border: 1px solid var(--line); border-radius: var(--r-md); background: color-mix(in srgb, var(--muted-surface) 68%, transparent);
  }
  .cell-label {
    position: static; width: auto; height: auto; overflow: visible; clip-path: none;
    margin: 0; font-size: var(--fs-11, 11px); font-weight: 700; color: var(--ink-3);
  }
  .number-actions {
    display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px;
    padding-top: 12px; border-top: 1px solid var(--line);
  }
  .number-actions > * { width: 100%; min-height: 44px; justify-content: center; }
  .row-error { padding: 10px 12px; border-radius: var(--r-md); background: var(--bad-soft); }
  .row-warning { background: var(--warn-soft); }
  .registry-more { border: 1px solid var(--line); border-radius: 16px; background: var(--surface); }
}
@container (max-width: 460px) {
  .number-row { padding: 14px; border-radius: 16px; }
  .number-public { grid-column: auto; }
  .number-actions > :last-child:nth-child(odd) { grid-column: 1 / -1; }
}
@media (pointer: coarse) {
  .number-actions :is(.btn, a) { min-height: 44px; }
}
</style>

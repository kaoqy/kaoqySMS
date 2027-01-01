<template>
  <div class="sd-page redeem-desk">
    <!-- @vue-generic {import('@/api/siteTypes').RedeemCodeRow} -->
    <DeskList label="兑换码" :path="path" :params="filters" :revision="revision" @loaded="onLoaded">
      <template #toolbar="{ busy: listBusy, reload }">
        <header class="sd-toolbar">
          <div>
            <p class="eyebrow accent">REDEEM CODE LEDGER</p>
            <h2 ref="ledgerHeading" class="section-title" tabindex="-1">兑换码清单</h2>
            <p class="sd-note">清单只显示脱敏值。有效期只决定何时还能用码，不会改变号码的服务期。</p>
          </div>
          <div class="sd-actions">
            <AppButton size="sm" variant="outline" :loading="listBusy" :disabled="listBusy || busy" @click="reload">
              <template #icon><Icon name="refresh" :size="15" /></template>刷新清单
            </AppButton>
            <AppButton variant="primary" aria-haspopup="dialog" :disabled="busy" @click="openGenerate">
              <template #icon><Icon name="plus" :size="16" /></template>生成兑换码
            </AppButton>
          </div>
        </header>
        <div class="status-filter"><DeskFilters v-model="status" :options="statusOptions" label="按状态筛选兑换码" /></div>
      </template>
      <template #default="{ items }">
        <div v-if="selected.size" class="bulk-bar" role="region" aria-label="批量操作">
          <p role="status">已选 <strong class="mono">{{ selected.size }}</strong> 枚兑换码<template v-if="bulkProgress"> · {{ bulkProgress }}</template></p>
          <div class="sd-actions">
            <AppButton size="sm" variant="outline" :disabled="busy || !bulkTargets(items, false).length" @click="bulkSetDisabled(items, false)">批量启用</AppButton>
            <AppButton size="sm" variant="outline" class="disable-action" :disabled="busy || !bulkTargets(items, true).length" @click="confirmBulkDisable(items)">批量停用</AppButton>
            <AppButton size="sm" variant="ghost" :disabled="busy" @click="clearSelection">清除选择</AppButton>
          </div>
        </div>
        <div class="code-tools">
          <div class="sort-bar-wrap">
            <ListSortBar :options="sort.options.value" :state="sort.state.value" note="本页排序" @pick="sort.pick" @flip="sort.flip" />
          </div>
          <p v-if="sort.state.value.key" class="faint sort-scope" role="status">本页排序</p>
          <AppButton size="sm" variant="ghost" @click="exportCsv(items)">导出本页 CSV</AppButton>
        </div>
        <div class="card sd-ledger code-ledger">
          <div class="sd-ledger-head">
            <SortHeader label="兑换码 / 状态" sort-key="status" :state="sort.state.value" @toggle="sort.toggle" />
            <SortHeader label="已用 / 上限" sort-key="used" :state="sort.state.value" @toggle="sort.toggle" />
            <SortHeader label="用码截止（上海时间）" sort-key="expires" :state="sort.state.value" @toggle="sort.toggle" />
            <SortHeader label="创建信息" sort-key="created" :state="sort.state.value" @toggle="sort.toggle" />
            <span>操作</span>
          </div>
          <ul role="list">
            <li v-for="row in sortedItems(items)" :key="row.id" class="sd-ledger-row" :class="{ selected: selected.has(row.id) }">
              <div class="sd-cell sd-primary-cell">
                <div class="code-title">
                  <label class="row-check">
                    <input type="checkbox" :checked="selected.has(row.id)" :disabled="busy"
                      :aria-label="`选择兑换码 ${row.code_masked}`" @change="toggleSelect(row.id, ($event.target as HTMLInputElement).checked)" />
                  </label>
                  <strong class="sd-name mono">{{ row.code_masked }}</strong>
                </div>
                <span class="pill" :class="codeStatus[row.status].tone"><span class="dot" aria-hidden="true" />{{ codeStatus[row.status].label }}</span>
                <p class="sd-note"><span class="mono">{{ row.package_id || '任意套餐' }}</span> · 标注 {{ row.duration_days }} 天</p>
                <p v-if="row.note" class="sd-note">备注：{{ row.note }}</p>
              </div>
              <div class="sd-cell">
                <span class="sd-cell-label">已用 / 上限</span>
                <span class="mono"><strong>{{ row.used_count }}</strong> / {{ row.max_uses }}</span>
              </div>
              <div class="sd-cell">
                <span class="sd-cell-label">用码截止（上海时间）</span>
                <time v-if="row.expires_at" class="mono" :datetime="row.expires_at">{{ shanghaiMinute(row.expires_at).replace('T', ' ') || '—' }}</time>
                <span v-else class="faint">不限时</span>
              </div>
              <div class="sd-cell code-creator">
                <span class="sd-cell-label">创建信息</span>
                <span>{{ row.created_by ?? '—' }}</span>
                <time v-if="row.created_at" class="sd-note mono" :datetime="row.created_at">{{ dateTime(row.created_at) }}（本机时间）</time>
              </div>
              <div class="sd-cell sd-actions">
                <AppButton variant="outline" size="sm" aria-haspopup="dialog" :disabled="busy" :aria-label="`编辑兑换码 ${row.code_masked}`" @click="openEdit(row)">编辑</AppButton>
                <AppButton v-if="row.disabled" variant="ghost" size="sm" :loading="toggling === row.id" :disabled="busy"
                  :aria-label="`启用兑换码 ${row.code_masked}`" @click="enable(row)">启用</AppButton>
                <AppButton v-else variant="ghost" size="sm" class="disable-action" aria-haspopup="dialog" :disabled="busy"
                  :aria-label="`停用兑换码 ${row.code_masked}`" @click="openDisable(row)">停用</AppButton>
              </div>
            </li>
          </ul>
        </div>
      </template>
      <template #empty>
        <EmptyState :icon="status ? 'search' : 'ticket'" :title="status ? '暂无该状态的兑换码' : '尚无兑换码'"
          :hint="status ? '切换状态，或查看全部兑换码。' : '生成兑换码后，可发给站点用户兑换已有号码。'">
          <template v-if="status" #action><AppButton variant="outline" size="sm" @click="clearFilter">查看全部</AppButton></template>
        </EmptyState>
      </template>
    </DeskList>

    <AppModal :model-value="generateOpen" :title="codes.length ? '保存本批兑换码' : '批量生成兑换码'"
      :subtitle="codes.length ? `本次共生成 ${codes.length} 枚` : '用码兑换的是现有号码，不会触发上游付款。'"
      :close-on-backdrop="false" @update:model-value="closeGenerate">
      <div v-if="codes.length" class="sd-stack">
        <p ref="revealNotice" class="notice warn" tabindex="-1"><Icon name="shield" :size="17" />完整兑换码只在这里显示一次。关闭或刷新后无法找回，请先复制到安全位置。</p>
        <ul class="code-slip" aria-label="刚生成的完整兑换码" role="list">
          <li v-for="code in codes" :key="code"><code class="mono">{{ code }}</code><CopyButton :text="code" label="复制此码" /></li>
        </ul>
      </div>
      <form v-else id="redeem-generate-form" class="sd-stack" @submit.prevent="generate">
        <div class="sd-form-grid">
          <label class="field" for="redeem-create-count"><span class="field-label">生成数量</span>
            <input id="redeem-create-count" v-model="form.count" class="sd-input mono" type="number" min="1" max="50" step="1" required :disabled="generating" />
          </label>
          <label class="field" for="redeem-create-uses"><span class="field-label">每码可用次数</span>
            <input id="redeem-create-uses" v-model="form.uses" class="sd-input mono" type="number" min="1" max="1000" step="1" required :disabled="generating" />
          </label>
          <div class="field">
            <label for="redeem-create-package" class="field-label">限制套餐 ID <span class="faint">（选填）</span></label>
            <AppInput v-model="form.packageId" input-id="redeem-create-package" mono placeholder="留空不限套餐" :maxlength="64" :disabled="generating" />
          </div>
          <label class="field" for="redeem-create-days"><span class="field-label">标注天数</span>
            <input id="redeem-create-days" v-model="form.days" class="sd-input mono" type="number" min="1" max="3650" step="1" aria-describedby="redeem-duration-hint" required :disabled="generating" />
            <span id="redeem-duration-hint" class="field-hint">仅作标注，不延长上游号码有效期。</span>
          </label>
          <label class="field sd-wide-field" for="redeem-create-expiry"><span class="field-label">用码截止时间（上海时间，选填）</span>
            <input id="redeem-create-expiry" v-model="form.expiry" class="sd-input mono" type="datetime-local" step="60" aria-describedby="redeem-expiry-hint" :disabled="generating" />
            <span id="redeem-expiry-hint" class="field-hint">按上海时间填写；留空表示不设截止时间。</span>
          </label>
          <div class="field sd-wide-field">
            <label for="redeem-create-note" class="field-label">内部备注 <span class="faint">（选填）</span></label>
            <AppInput v-model="form.note" input-id="redeem-create-note" placeholder="例如发放批次；不要填写密码或完整兑换码" :maxlength="500" :disabled="generating" />
          </div>
        </div>
        <p v-if="generateError" class="notice bad" role="alert"><Icon name="alert" :size="17" />{{ generateError }}</p>
      </form>
      <template #footer>
        <template v-if="codes.length">
          <CopyButton :text="codes.join('\n')" label="复制全部" variant="primary" size="md" />
          <AppButton variant="outline" @click="closeGenerate(false)">关闭并隐藏兑换码</AppButton>
        </template>
        <template v-else>
          <AppButton variant="ghost" :disabled="generating" @click="closeGenerate(false)">取消</AppButton>
          <AppButton type="submit" form="redeem-generate-form" variant="primary" :loading="generating">{{ generating ? '正在生成…' : '生成兑换码' }}</AppButton>
        </template>
      </template>
    </AppModal>

    <AppModal :model-value="!!editRow" title="编辑兑换码" :subtitle="editRow?.code_masked" :close-on-backdrop="false"
      @update:model-value="closeEdit">
      <form v-if="editRow" id="redeem-edit-form" class="sd-stack" @submit.prevent="saveEdit">
        <div class="field">
          <label for="redeem-edit-uses" class="field-label">可用次数上限</label>
          <input id="redeem-edit-uses" v-model="edit.uses" class="sd-input mono" type="number" :min="Math.max(1, editRow.used_count)"
            max="1000" step="1" aria-describedby="redeem-edit-uses-hint" required :disabled="saving" />
          <p id="redeem-edit-uses-hint" class="field-hint">已兑换 {{ editRow.used_count }} 次；上限不能低于已用次数。</p>
        </div>
        <div class="field">
          <label for="redeem-edit-expiry" class="field-label">用码截止时间（上海时间）</label>
          <input id="redeem-edit-expiry" v-model="edit.expiry" class="sd-input mono" type="datetime-local" step="60"
            aria-describedby="redeem-edit-expiry-hint" :disabled="saving || edit.clearExpiry" />
          <p id="redeem-edit-expiry-hint" class="field-hint">按上海时间填写。留空保留现状；要删除已设截止时间，请勾选「移除截止时间」。</p>
        </div>
        <label v-if="editRow.expires_at" class="edit-check"><input v-model="edit.clearExpiry" type="checkbox" :disabled="saving" />移除截止时间</label>
        <label class="edit-check"><input v-model="edit.disabled" type="checkbox" :disabled="saving" />停用此码（不影响已完成的兑换）</label>
        <p v-if="editError" class="notice bad" role="alert"><Icon name="alert" :size="17" />{{ editError }}</p>
      </form>
      <template #footer>
        <AppButton variant="ghost" :disabled="saving" @click="closeEdit(false)">取消</AppButton>
        <AppButton type="submit" form="redeem-edit-form" variant="primary" :loading="saving" :disabled="!changed">保存修改</AppButton>
      </template>
    </AppModal>

    <AppModal :model-value="!!disableRow" title="停用兑换码？" :subtitle="disableRow?.code_masked" :close-on-backdrop="false"
      @update:model-value="closeDisable">
      <p>停用后不能再用此码兑换。记录和已兑换号码不受影响，可在「编辑」中重新启用。</p>
      <p v-if="disableError" class="notice bad" role="alert"><Icon name="alert" :size="17" />{{ disableError }}</p>
      <template #footer>
        <AppButton variant="ghost" :disabled="disabling" @click="closeDisable(false)">保留当前状态</AppButton>
        <AppButton variant="danger" :loading="disabling" @click="disable">确认停用</AppButton>
      </template>
    </AppModal>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useDialog, useMessage } from '@/feedback'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import AppModal from '@/components/AppModal.vue'
import CopyButton from '@/components/CopyButton.vue'
import EmptyState from '@/components/EmptyState.vue'
import Icon from '@/components/Icon.vue'
import DeskFilters from '@/components/admin/DeskFilters.vue'
import ListSortBar from '@/components/admin/ListSortBar.vue'
import SortHeader from '@/components/admin/SortHeader.vue'
import DeskList from '@/components/siteDesk/DeskList.vue'
import { apiDelete, apiPatch, apiPost, ApiError } from '@/api/client'
import type { CreateRedeemCodes, RedeemCodeRow, RedeemCodeStatus, UpdateRedeemCode } from '@/api/siteTypes'
import { csvFilename, downloadCsv } from '@/utils/csvExport'
import { expiryTimestamp } from '@/utils/expiry'
import { dateTime } from '@/utils/time'
import { useListSort } from '@/utils/useListSort'
import { useQueryFilters } from '@/utils/useQueryFilters'
import { nameSummary, runBulk, useSelection } from '@/utils/useSelection'

const path = '/admin/redeem/redeem-codes'
const codeStatus = {
  active: { label: '可用', tone: 'ok' }, disabled: { label: '已停用', tone: 'mute' },
  expired: { label: '已过期', tone: 'warn' }, exhausted: { label: '次数用尽', tone: 'mute' },
} satisfies Record<RedeemCodeStatus, { label: string; tone: string }>
const statusOptions = [
  { value: '', label: '全部' }, ...Object.entries(codeStatus).map(([value, { label }]) => ({ value, label })),
]
const message = useMessage()
const dialog = useDialog()
const status = ref('')
useQueryFilters({ status })
if (!(status.value in codeStatus)) status.value = ''
const filters = computed(() => ({ status: status.value || undefined }))
const revision = ref(0)
const { selected, toggle: toggleSelect, clear: clearSelection, prune: pruneSelection, retainFailed } = useSelection()
const toggling = ref<number | null>(null)
const bulkBusy = ref(false)
const bulkProgress = ref('')
const busy = computed(() => bulkBusy.value || toggling.value !== null)
watch(status, () => clearSelection())
/** DeskList 每页加载后修剪选择：只保留当前页仍存在的码。 */
function onLoaded(data: { items: RedeemCodeRow[] }) {
  pruneSelection(data.items.map((row) => row.id))
}
const ledgerHeading = ref<HTMLElement | null>(null)
let live = true

const generateOpen = ref(false)
const generating = ref(false)
const generateError = ref('')
const codes = ref<string[]>([])
const revealNotice = ref<HTMLElement | null>(null)
const defaults = () => ({ count: 1, uses: 1, days: 30, packageId: '', expiry: '', note: '' })
const form = ref(defaults())
const editRow = ref<RedeemCodeRow | null>(null)
const edit = ref({ uses: 1, expiry: '', clearExpiry: false, disabled: false })
const saving = ref(false)
const editError = ref('')
const changed = computed(() => editRow.value !== null && (
  edit.value.uses !== editRow.value.max_uses || edit.value.disabled !== editRow.value.disabled || edit.value.clearExpiry ||
  (!!edit.value.expiry && edit.value.expiry !== shanghaiMinute(editRow.value.expires_at))
))
const disableRow = ref<RedeemCodeRow | null>(null)
const disabling = ref(false)
const disableError = ref('')

// Convert the stored instant to Shanghai wall time before populating the native minute input.
// Only the local minute string is sent back; applying the browser's offset would change the deadline.
const shanghaiFormatter = new Intl.DateTimeFormat('sv-SE', {
  timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit',
  hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
})
function shanghaiMinute(value: string | null) {
  const stamp = expiryTimestamp(value)
  if (stamp === null) return ''
  const { year, month, day, hour, minute } = Object.fromEntries(shanghaiFormatter.formatToParts(stamp).map(part => [part.type, part.value]))
  return `${year}-${month}-${day}T${hour}:${minute}`
}
function validMinute(value: string) {
  return /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(value) && (expiryTimestamp(value) ?? 0) > Date.now()
}
function validInt(value: number, min: number, max: number) {
  return Number.isInteger(value) && value >= min && value <= max
}
function writeError(err: unknown, fallback: string) {
  return err instanceof ApiError && err.status >= 400 && err.status < 500 ? err.message : fallback
}
function clearFilter() { status.value = ''; ledgerHeading.value?.focus() }

// DeskList 服务端分页（20/页）：排序只作用于本页，UI 已标注「本页排序」。
const sort = useListSort(
  { status: 'asc', used: 'desc', expires: 'asc', created: 'desc' },
  { status: '状态', used: '已用次数', expires: '用码截止', created: '创建时间' },
)
function sortedItems(items: RedeemCodeRow[]) {
  return sort.sortArray(items, {
    status: (row) => codeStatus[row.status].label,
    used: (row) => row.used_count,
    expires: (row) => expiryTimestamp(row.expires_at),
    created: (row) => expiryTimestamp(row.created_at),
  })
}
function exportCsv(items: RedeemCodeRow[]) {
  // 只导出脱敏值，与列表展示一致；完整兑换码前端不持有。
  const rows = sortedItems(items)
  downloadCsv(csvFilename('redeem-codes'),
    ['兑换码（脱敏）', '状态', '已用', '上限', '标注天数', '限制套餐', '用码截止', '备注', '创建时间', '创建者'],
    rows.map((row) => [
      row.code_masked, codeStatus[row.status].label, row.used_count, row.max_uses,
      row.duration_days, row.package_id, row.expires_at, row.note, row.created_at, row.created_by,
    ]))
  message.success(`已导出本页 ${rows.length} 枚兑换码（脱敏值）`)
}

function openGenerate() {
  form.value = defaults()
  generateError.value = ''
  codes.value = []
  generateOpen.value = true
}
function closeGenerate(open: boolean) {
  if (open || generating.value) return
  generateOpen.value = false
  codes.value = []
}
async function generate() {
  if (generating.value || !generateOpen.value || codes.value.length) return
  const { count, uses, days, packageId, expiry, note } = form.value
  generateError.value = ''
  if (!validInt(count, 1, 50) || !validInt(uses, 1, 1000) || !validInt(days, 1, 3650)) {
    generateError.value = '请在输入框标注的范围内填写整数。'
    return
  }
  if (expiry && !validMinute(expiry)) { generateError.value = '请输入将来的截止日期和时间（上海时间）。'; return }
  const payload: CreateRedeemCodes = {
    count, max_uses: uses, duration_days: days,
    package_id: packageId.trim() || undefined, expires_at: expiry || undefined, note: note.trim() || undefined,
  }
  generating.value = true
  try {
    const data = await apiPost<{ codes: string[] }>(path, payload)
    if (!live) return
    codes.value = data.codes
    revision.value++
    message.success(`已生成 ${data.codes.length} 枚兑换码，清单中只显示脱敏值`)
    await nextTick()
    revealNotice.value?.focus()
  } catch (err) {
    if (live) generateError.value = writeError(err, '无法确认是否已生成。请关闭弹窗、刷新清单核对后再试，以免重复生成。')
  } finally { generating.value = false }
}
function openEdit(row: RedeemCodeRow) {
  editError.value = ''
  edit.value = { uses: row.max_uses, expiry: shanghaiMinute(row.expires_at), clearExpiry: false, disabled: row.disabled }
  editRow.value = row
}
function closeEdit(open: boolean) { if (!open && !saving.value) editRow.value = null }
async function saveEdit() {
  const row = editRow.value
  if (!row || saving.value || !changed.value) return
  const { uses, expiry, clearExpiry, disabled } = edit.value
  editError.value = ''
  const payload: UpdateRedeemCode = {}
  if (uses !== row.max_uses) {
    if (!validInt(uses, Math.max(1, row.used_count), 1000)) { editError.value = '可用次数应为 1–1000，且不能低于已用次数。'; return }
    payload.max_uses = uses
  }
  if (disabled !== row.disabled) payload.disabled = disabled
  if (clearExpiry) payload.expires_at = null
  else if (expiry && expiry !== shanghaiMinute(row.expires_at)) {
    if (!validMinute(expiry)) { editError.value = '请输入将来的截止日期和时间（上海时间）。'; return }
    payload.expires_at = expiry
  }
  saving.value = true
  try {
    await apiPatch<RedeemCodeRow>(`${path}/${row.id}`, payload)
    if (!live) return
    editRow.value = null
    if (payload.disabled === true) message.undo('兑换码已停用，历史兑换记录保留', () => undoDisable(row))
    else message.success('兑换码已更新')
    revision.value++
    await nextTick()
    ledgerHeading.value?.focus({ preventScroll: true })
  } catch (err) {
    if (live) editError.value = writeError(err, '未能保存修改，请刷新清单后重试。')
  } finally { saving.value = false }
}
function openDisable(row: RedeemCodeRow) {
  disableError.value = ''
  disableRow.value = row
}
function closeDisable(open: boolean) { if (!open && !disabling.value) disableRow.value = null }
async function disable() {
  const row = disableRow.value
  if (!row || disabling.value) return
  disabling.value = true
  disableError.value = ''
  try {
    await apiDelete(`${path}/${row.id}`)
    if (!live) return
    disableRow.value = null
    message.undo('兑换码已停用，历史兑换记录保留', () => undoDisable(row))
    revision.value++
    await nextTick()
    ledgerHeading.value?.focus({ preventScroll: true })
  } catch (err) {
    if (live) disableError.value = writeError(err, '暂时无法停用，请刷新清单后重试。')
  } finally { disabling.value = false }
}
/** 已停用行直达启用：PATCH {disabled:false}，revision 重拉拿服务端计算状态。 */
async function enable(row: RedeemCodeRow) {
  if (busy.value) return
  toggling.value = row.id
  try {
    await apiPatch<RedeemCodeRow>(`${path}/${row.id}`, { disabled: false })
    if (!live) return
    message.success('兑换码已启用')
    revision.value++
  } catch (err) {
    if (live) message.error(writeError(err, '暂时无法启用，请刷新清单后重试。'))
  } finally { toggling.value = null }
}

async function undoDisable(row: RedeemCodeRow) {
  try {
    await apiPatch<RedeemCodeRow>(`${path}/${row.id}`, { disabled: false })
  } catch (err) {
    message.error(writeError(err, '撤销停用失败，请在清单中手动启用。'))
    throw err // 保留 undo toast，让用户可重试
  }
  if (!live) return
  message.success('已撤销停用')
  revision.value++
}

function bulkTargets(items: RedeemCodeRow[], disabled: boolean) {
  return items.filter((row) => selected.has(row.id) && row.disabled !== disabled)
}

function confirmBulkDisable(items: RedeemCodeRow[]) {
  const targets = bulkTargets(items, true)
  if (busy.value || !targets.length) return
  dialog.warning({
    title: `批量停用 ${targets.length} 枚兑换码？`,
    content: `将停用：${nameSummary(targets.map((row) => row.code_masked))}。停用后不能再用这些码兑换，记录和已兑换号码不受影响，可重新启用。`,
    positiveText: `停用 ${targets.length} 枚`,
    negativeText: '保留当前状态',
    onPositiveClick: () => { void bulkSetDisabled(items, true) },
  })
}

/** 批量启停逐个调用单条接口，全部完成后 revision++ 一次重拉（不逐条刷新）。 */
async function bulkSetDisabled(items: RedeemCodeRow[], disabled: boolean) {
  const targets = bulkTargets(items, disabled)
  if (busy.value || !targets.length) return
  bulkBusy.value = true
  const verb = disabled ? '停用' : '启用'
  try {
    const { ok, failed } = await runBulk(targets, async (row) => {
      try {
        if (disabled) await apiDelete(`${path}/${row.id}`)
        else await apiPatch<RedeemCodeRow>(`${path}/${row.id}`, { disabled: false })
        return true
      } catch {
        return false
      }
    }, (done, count) => { bulkProgress.value = `${verb}中 ${done}/${count}` })
    retainFailed(failed.map((row) => row.id))
    if (ok.length) revision.value++
    if (!live) return
    if (failed.length) {
      message.warning(`已${verb} ${ok.length} 枚，失败 ${failed.length} 枚（${nameSummary(failed.map((row) => row.code_masked), 3)}），失败项已保留选中`)
    } else if (disabled) {
      message.undo(`已批量停用 ${ok.length} 枚兑换码`, async () => {
        let restored = 0
        for (const row of ok) {
          try {
            await apiPatch<RedeemCodeRow>(`${path}/${row.id}`, { disabled: false })
            restored++
          } catch { /* 汇总里报告 */ }
        }
        if (restored) revision.value++
        if (restored === ok.length) message.success('已撤销批量停用')
        else message.warning(`撤销完成 ${restored}/${ok.length} 枚，其余请手动启用`)
      })
    } else message.success(`已批量启用 ${ok.length} 枚兑换码`)
  } finally {
    bulkProgress.value = ''
    bulkBusy.value = false
  }
}
onBeforeUnmount(() => { live = false; codes.value = [] })
</script>

<style scoped>
.redeem-desk h2 { margin: 3px 0 5px; }
.status-filter { border-block: 1px solid var(--line); }
.code-ledger { --sd-columns: minmax(0, 1.34fr) minmax(0, .65fr) minmax(0, .95fr) minmax(0, 1fr) minmax(109px, .63fr); }
.code-ledger .sd-ledger-head span:last-child { text-align: end; }
.disable-action { color: var(--bad); }
.bulk-bar {
  display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 6px 14px;
  margin-bottom: 10px; padding: 8px 12px;
  border: 1px solid var(--line-strong); border-radius: var(--r-md, 10px); background: var(--acc-soft);
  font-size: var(--fs-13, 13px);
}
.sd-ledger-row.selected { background: var(--acc-soft); }
.code-title { display: flex; align-items: center; gap: 8px; min-width: 0; }
.row-check { display: inline-flex; align-items: center; min-height: 40px; padding-inline: 2px; cursor: pointer; }
.row-check input { width: 18px; height: 18px; accent-color: var(--acc); cursor: pointer; }
@media (pointer: coarse) { .row-check { min-height: 44px; } }
.edit-check { display: flex; align-items: center; gap: 9px; min-height: 44px; cursor: pointer; }
.edit-check input { width: 17px; height: 17px; flex: none; margin: 0; accent-color: var(--acc); }
.code-slip { border-block: 1px solid var(--line); }
.code-slip li { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 3px 10px; padding: 5px 9px; }
.code-slip li + li { border-top: 1px solid var(--line); }
.code-slip code { font-size: var(--fs-16); font-weight: var(--fw-bold); overflow-wrap: anywhere; }
.code-tools { display: flex; align-items: center; justify-content: flex-end; flex-wrap: wrap; gap: 2px 10px; }
.sort-bar-wrap { display: none; margin-inline-end: auto; }
.sort-scope { font-size: var(--fs-12, 12px); margin-inline-end: auto; }
@container (max-width: 690px) {
  .code-creator { grid-column: 1 / -1; }
  .sort-bar-wrap { display: block; }
  .sort-scope { display: none; }
}
</style>

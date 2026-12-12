<template>
  <div class="sd-page redeem-desk">
    <!-- @vue-generic {import('@/api/siteTypes').RedeemCodeRow} -->
    <DeskList label="兑换码" :path="path" :params="filters" :revision="revision">
      <template #toolbar="{ busy, reload }">
        <header class="sd-toolbar">
          <div>
            <p class="eyebrow accent">REDEEM CODE LEDGER</p>
            <h2 ref="ledgerHeading" class="section-title" tabindex="-1">兑换码清单</h2>
            <p class="sd-note">清单只显示脱敏值。有效期只决定何时还能用码，不会改变号码的服务期。</p>
          </div>
          <div class="sd-actions">
            <AppButton size="sm" variant="outline" :loading="busy" @click="reload">
              <template #icon><Icon name="refresh" :size="15" /></template>刷新清单
            </AppButton>
            <AppButton variant="primary" aria-haspopup="dialog" @click="openGenerate">
              <template #icon><Icon name="plus" :size="16" /></template>生成兑换码
            </AppButton>
          </div>
        </header>
        <div class="status-filter"><DeskFilters v-model="status" :options="statusOptions" label="按状态筛选兑换码" /></div>
        <p v-if="feedback" class="notice ok" role="status"><Icon name="checkCircle" :size="17" />{{ feedback }}</p>
      </template>
      <template #default="{ items }">
        <div class="card sd-ledger code-ledger">
          <div class="sd-ledger-head" aria-hidden="true"><span>兑换码 / 状态</span><span>已用 / 上限</span><span>用码截止（上海时间）</span><span>创建信息</span><span>操作</span></div>
          <ul role="list">
            <li v-for="row in items" :key="row.id" class="sd-ledger-row">
              <div class="sd-cell sd-primary-cell">
                <strong class="sd-name mono">{{ row.code_masked }}</strong>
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
                <AppButton variant="outline" size="sm" aria-haspopup="dialog" :aria-label="`编辑兑换码 ${row.code_masked}`" @click="openEdit(row)">编辑</AppButton>
                <AppButton v-if="!row.disabled" variant="ghost" size="sm" class="disable-action" aria-haspopup="dialog"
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
            <span id="redeem-expiry-hint" class="field-hint">按中国标准时间 UTC+8 填写；留空表示不设截止时间。</span>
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
          <p id="redeem-edit-expiry-hint" class="field-hint">按 UTC+8 填写。留空保留现状；要删除已设截止时间，请勾选「移除截止时间」。</p>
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
import { computed, nextTick, onBeforeUnmount, ref } from 'vue'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import AppModal from '@/components/AppModal.vue'
import CopyButton from '@/components/CopyButton.vue'
import EmptyState from '@/components/EmptyState.vue'
import Icon from '@/components/Icon.vue'
import DeskFilters from '@/components/admin/DeskFilters.vue'
import DeskList from '@/components/siteDesk/DeskList.vue'
import { apiDelete, apiPatch, apiPost, ApiError } from '@/api/client'
import type { CreateRedeemCodes, RedeemCodeRow, RedeemCodeStatus, UpdateRedeemCode } from '@/api/siteTypes'
import { expiryTimestamp } from '@/utils/expiry'
import { dateTime } from '@/utils/time'

const path = '/admin/redeem/redeem-codes'
const codeStatus = {
  active: { label: '可用', tone: 'ok' }, disabled: { label: '已停用', tone: 'mute' },
  expired: { label: '已过期', tone: 'warn' }, exhausted: { label: '次数用尽', tone: 'mute' },
} satisfies Record<RedeemCodeStatus, { label: string; tone: string }>
const statusOptions = [
  { value: '', label: '全部' }, ...Object.entries(codeStatus).map(([value, { label }]) => ({ value, label })),
]
const status = ref('')
const filters = computed(() => ({ status: status.value || undefined }))
const revision = ref(0)
const feedback = ref('')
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

function openGenerate() {
  form.value = defaults()
  feedback.value = generateError.value = ''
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
    feedback.value = `已生成 ${data.codes.length} 枚兑换码，清单中只显示脱敏值。`
    await nextTick()
    revealNotice.value?.focus()
  } catch (err) {
    if (live) generateError.value = writeError(err, '无法确认是否已生成。请关闭弹窗、刷新清单核对后再试，以免重复生成。')
  } finally { generating.value = false }
}
function openEdit(row: RedeemCodeRow) {
  feedback.value = editError.value = ''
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
    feedback.value = '兑换码已更新。'
    revision.value++
    await nextTick()
    ledgerHeading.value?.focus({ preventScroll: true })
  } catch (err) {
    if (live) editError.value = writeError(err, '未能保存修改，请刷新清单后重试。')
  } finally { saving.value = false }
}
function openDisable(row: RedeemCodeRow) {
  feedback.value = disableError.value = ''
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
    feedback.value = '兑换码已停用，历史兑换记录保留。'
    revision.value++
    await nextTick()
    ledgerHeading.value?.focus({ preventScroll: true })
  } catch (err) {
    if (live) disableError.value = writeError(err, '暂时无法停用，请刷新清单后重试。')
  } finally { disabling.value = false }
}
onBeforeUnmount(() => { live = false; codes.value = [] })
</script>

<style scoped>
.redeem-desk h2 { margin: 3px 0 5px; }
.status-filter { border-block: 1px solid var(--line); }
.code-ledger { --sd-columns: minmax(0, 1.34fr) minmax(0, .65fr) minmax(0, .95fr) minmax(0, 1fr) minmax(109px, .63fr); }
.code-ledger .sd-ledger-head span:last-child { text-align: end; }
.disable-action { color: var(--bad); }
.edit-check { display: flex; align-items: center; gap: 9px; min-height: 44px; cursor: pointer; }
.edit-check input { width: 17px; height: 17px; flex: none; margin: 0; accent-color: var(--acc); }
.code-slip { border-block: 1px solid var(--line); }
.code-slip li { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 3px 10px; padding: 5px 9px; }
.code-slip li + li { border-top: 1px solid var(--line); }
.code-slip code { font-size: var(--fs-16); font-weight: var(--fw-bold); overflow-wrap: anywhere; }
@container (max-width: 690px) { .code-creator { grid-column: 1 / -1; } }
</style>

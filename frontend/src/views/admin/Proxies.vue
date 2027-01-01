<template>
  <section class="proxy-sheet" aria-labelledby="proxy-title" :aria-busy="loading">
    <header class="proxy-head">
      <div>
        <p class="eyebrow">PROXY / KITESIM</p>
        <h2 id="proxy-title" ref="proxyTitle" class="section-title" tabindex="-1">代理清单</h2>
        <p class="faint intro">SOCKS5 或 HTTP(S) 出口；在账号详情中绑定。连接失败时不会改为直连。</p>
      </div>
      <div class="proxy-actions">
        <AppButton size="sm" variant="outline" :loading="loading" :disabled="busy" @click="load(page)">
          <template #icon><Icon name="refresh" :size="15" /></template>刷新
        </AppButton>
        <AppButton size="sm" variant="outline" aria-haspopup="dialog" @click="openSubscription">
          <template #icon><Icon name="link" :size="15" /></template>订阅导入
        </AppButton>
        <AppButton size="sm" variant="primary" aria-haspopup="dialog" @click="openEditor()">
          <template #icon><Icon name="plus" :size="15" /></template>新增代理
        </AppButton>
      </div>
    </header>

    <div class="proxy-filters">
      <DeskFilters :model-value="status" :options="STATUS_FILTERS" label="按代理状态筛选" @update:model-value="setStatus" />
      <AppButton v-if="status" size="sm" variant="ghost" @click="setStatus('')">清除筛选</AppButton>
    </div>

    <!-- 刷新出错但已有行时只显错误条，清单不整表消失。 -->
    <div v-if="listError && rows.length" class="notice bad list-error" role="alert">
      <span>{{ listError }}</span>
      <AppButton size="sm" variant="outline" @click="load(page)">重试</AppButton>
    </div>
    <DeskState v-if="listError && !rows.length" kind="error" title="无法读取代理清单" :hint="listError">
      <template #action><AppButton size="sm" variant="outline" @click="load(page)">重试</AppButton></template>
    </DeskState>
    <DeskState v-else-if="loading && !rows.length" kind="loading" icon="clock" title="正在读取代理…" />
    <DeskState v-else-if="!rows.length" :icon="status ? 'search' : 'server'"
      :title="status ? '没有匹配的代理' : '尚无代理'"
      :hint="status ? '试试其他状态，或查看全部代理。' : '新增或订阅导入 SOCKS5 / HTTP(S) 代理，再到账号详情中绑定。'">
      <template #action>
        <AppButton v-if="status" size="sm" variant="outline" @click="setStatus('')">查看全部</AppButton>
        <template v-else>
          <AppButton size="sm" variant="primary" aria-haspopup="dialog" @click="openEditor()">新增代理</AppButton>
          <AppButton size="sm" variant="outline" aria-haspopup="dialog" @click="openSubscription">订阅导入</AppButton>
        </template>
      </template>
    </DeskState>
    <template v-else>
      <div class="proxy-tools">
        <p class="faint" role="status">
          显示 <strong class="mono">{{ rows.length }}</strong> / 共 <strong class="mono">{{ total }}</strong> 个代理
          <template v-if="sort.state.value.key"> · 本页排序</template>
        </p>
        <div class="proxy-actions">
          <AppButton size="sm" variant="ghost" :loading="batchTesting" :disabled="!batchTesting && (testing !== null || !activeRows.length)" @click="testAllActive">
            {{ batchTesting ? `批量测试中 ${batchProgress}` : `批量测试本页启用代理（${activeRows.length}）` }}
          </AppButton>
          <AppButton size="sm" variant="ghost" @click="exportCsv">导出本页 CSV</AppButton>
        </div>
      </div>
      <div v-if="selected.size" class="bulk-bar" role="region" aria-label="批量操作">
        <p role="status">已选 <strong class="mono">{{ selected.size }}</strong> 个代理<template v-if="bulkProgress"> · {{ bulkProgress }}</template></p>
        <div class="proxy-actions">
          <AppButton size="sm" variant="outline" :disabled="busy || !bulkTargets('active').length" @click="bulkToggle('active')">批量启用</AppButton>
          <AppButton size="sm" variant="outline" :disabled="busy || !bulkTargets('disabled').length" @click="confirmBulkDisable">批量停用</AppButton>
          <AppButton size="sm" variant="outline" class="danger-action" :disabled="busy" @click="confirmBulkDelete">批量删除</AppButton>
          <AppButton size="sm" variant="ghost" :disabled="busy" @click="clearSelection">清除选择</AppButton>
        </div>
      </div>
      <div class="sort-bar-wrap">
        <ListSortBar :options="sort.options.value" :state="sort.state.value" note="本页排序" @pick="sort.pick" @flip="sort.flip" />
      </div>
      <div class="proxy-columns eyebrow">
        <SortHeader label="代理 / 地址" sort-key="name" :state="sort.state.value" @toggle="sort.toggle" />
        <SortHeader label="状态 / 认证" sort-key="status" :state="sort.state.value" @toggle="sort.toggle" />
        <span>操作</span>
      </div>
      <ul class="proxy-list" role="list">
        <li v-for="proxy in sortedRows" :key="proxy.id" class="proxy-row" :class="{ selected: selected.has(proxy.id) }">
          <div class="identity">
            <label class="row-check">
              <input type="checkbox" :checked="selected.has(proxy.id)" :disabled="busy"
                :aria-label="`选择代理 ${proxy.name}`" @change="toggleSelect(proxy.id, ($event.target as HTMLInputElement).checked)" />
            </label>
            <div class="identity-main">
              <h3>{{ proxy.name }} <span class="faint mono ref-id">#{{ proxy.id }}</span></h3>
              <p class="faint mono endpoint"><span class="scheme-tag">{{ proxySchemeLabel(proxy) }}</span> {{ proxyEndpoint(proxy) }}</p>
              <p v-if="proxy.note" class="faint row-note">{{ proxy.note }}</p>
            </div>
          </div>
          <div class="proxy-meta">
            <span class="pill" :class="proxy.status === 'active' ? 'ok' : 'mute'">
              <span class="dot" aria-hidden="true" />{{ proxy.status === 'active' ? '已启用' : '已停用' }}
            </span>
            <AppSwitch size="sm" :model-value="proxy.status === 'active'" :disabled="busy || testing === proxy.id"
              :aria-label="`${proxy.status === 'active' ? '停用' : '启用'}代理 ${proxy.name}`"
              @update:model-value="(value) => toggleStatus(proxy, value ? 'active' : 'disabled')" />
            <p class="faint auth-state">{{ proxy.has_auth ? '已配置认证' : '无需认证' }}</p>
          </div>
          <div class="proxy-actions row-actions">
            <AppButton size="sm" variant="outline" :loading="testing === proxy.id"
              :disabled="testing !== null || busy || proxy.status !== 'active'" :aria-label="`测试 ${proxy.name} 连通性`"
              @click="testProxy(proxy)">{{ testing === proxy.id ? '测试中…' : '测试连通' }}</AppButton>
            <AppButton size="sm" aria-haspopup="dialog" :disabled="testing === proxy.id || batchTesting || busy"
              :aria-label="`编辑代理 ${proxy.name}`" @click="openEditor(proxy)">编辑</AppButton>
            <AppButton size="sm" variant="danger" aria-haspopup="dialog" :disabled="testing === proxy.id || batchTesting || busy"
              :aria-label="`删除代理 ${proxy.name}`" @click="confirmDelete(proxy)">删除</AppButton>
          </div>
          <p v-if="testMessages[proxy.id]" class="notice test-result" :class="testMessages[proxy.id].tone" role="status">
            {{ testMessages[proxy.id].text }}
          </p>
        </li>
      </ul>
      <nav class="proxy-pager" aria-label="代理清单分页">
        <p class="faint" role="status">第 <strong class="mono">{{ page }}</strong> / {{ pages }} 页 · 共 {{ total }} 个代理</p>
        <div v-if="pages > 1" class="proxy-actions">
          <AppButton size="sm" variant="outline" :disabled="loading || busy || page <= 1" @click="load(page - 1)">上一页</AppButton>
          <AppButton size="sm" variant="outline" :disabled="loading || busy || page >= pages" @click="load(page + 1)">下一页</AppButton>
        </div>
      </nav>
    </template>
  </section>

  <AppModal :model-value="showEditor" :close-on-backdrop="!saving" :title="editing ? '编辑代理' : '新增代理'"
    subtitle="请只填写受信任的代理地址。" @update:model-value="(open) => { if (!saving) showEditor = open }">
    <form v-if="showEditor" class="proxy-form" @submit.prevent="save">
      <div class="form-field">
        <label for="proxy-name">名称</label>
        <AppInput v-model="draft.name" input-id="proxy-name" placeholder="例如：工作室出口" :maxlength="80" required :disabled="saving" />
      </div>
      <div class="field-grid">
        <div class="form-field">
          <label for="proxy-scheme">协议</label>
          <select id="proxy-scheme" v-model="draft.scheme" class="form-select" :disabled="saving">
            <option value="socks5">SOCKS5</option>
            <option value="http">HTTP</option>
            <option value="https">HTTPS</option>
          </select>
        </div>
        <div class="form-field">
          <label for="proxy-status">状态</label>
          <select id="proxy-status" v-model="draft.status" class="form-select" :disabled="saving">
            <option value="active">启用</option>
            <option value="disabled">已停用</option>
          </select>
        </div>
      </div>
      <div class="field-grid endpoint-grid">
        <div class="form-field">
          <label for="proxy-host">主机</label>
          <AppInput v-model="draft.host" input-id="proxy-host" placeholder="域名或 IP，不含协议" :maxlength="254" mono required :disabled="saving" />
        </div>
        <div class="form-field">
          <label for="proxy-port">端口</label>
          <AppInput v-model="draft.port" input-id="proxy-port" inputmode="numeric" placeholder="1080" :maxlength="5" mono required :disabled="saving" />
        </div>
      </div>
      <div class="field-grid">
        <div class="form-field">
          <label for="proxy-auth">认证</label>
          <select id="proxy-auth" v-model="draft.auth" class="form-select" :disabled="saving">
            <option v-if="editing?.has_auth" value="keep">保留现有凭据</option>
            <option value="none">无需认证</option>
            <option value="replace">{{ editing?.has_auth ? '替换用户名和密码' : '设置用户名和密码' }}</option>
          </select>
        </div>
      </div>
      <p v-if="draft.status === 'disabled'" class="form-hint faint">停用后，绑定该代理的账号将无法连接 KiteSim，且不会改为直连。</p>
      <div v-if="draft.auth === 'replace'" class="field-grid">
        <div class="form-field">
          <label for="proxy-username">SOCKS5 用户名</label>
          <AppInput v-model="draft.username" input-id="proxy-username" :maxlength="255" required :disabled="saving" />
        </div>
        <div class="form-field">
          <label for="proxy-password">SOCKS5 密码</label>
          <AppInput v-model="draft.password" input-id="proxy-password" type="password" autocomplete="new-password" :maxlength="255" required :disabled="saving" />
        </div>
      </div>
      <div class="form-field">
        <label for="proxy-note">备注（选填）</label>
        <AppInput v-model="draft.note" input-id="proxy-note" :maxlength="500" :disabled="saving" />
      </div>
      <p v-if="formError" class="notice bad" role="alert">{{ formError }}</p>
      <div class="proxy-actions form-actions">
        <AppButton :disabled="saving" @click="showEditor = false">取消</AppButton>
        <AppButton variant="primary" type="submit" :loading="saving">{{ editing ? '保存修改' : '新增代理' }}</AppButton>
      </div>
    </form>
  </AppModal>

  <AppModal :model-value="showSubscription" title="从订阅导入代理" subtitle="粘贴机场／代理服务商订阅地址，服务端解析 SOCKS5 与 HTTP(S) 线路。"
    :close-on-backdrop="!importing" @update:model-value="(open) => { if (!importing) showSubscription = open }">
    <form class="proxy-form" @submit.prevent="importSubscription">
      <div class="form-field">
        <label for="proxy-subscription-url">订阅 URL</label>
        <AppInput v-model="subscriptionUrl" input-id="proxy-subscription-url" type="text" mono
          placeholder="https://example.com/subscribe?token=…" :maxlength="2048" required :disabled="importing" />
      </div>
      <p class="faint form-hint">
        支持 Clash / mihomo YAML、Base64 与纯文本订阅，解析其中的 <code class="mono">socks5://</code>、
        <code class="mono">http://</code>、<code class="mono">https://</code> 线路；ss / vmess / trojan 等协议会跳过。
        重复代理自动跳过。订阅 URL 可能含凭据，请只使用可信地址。
      </p>
      <p v-if="subscriptionError" class="notice bad" role="alert">{{ subscriptionError }}</p>
      <div class="proxy-actions form-actions">
        <AppButton :disabled="importing" @click="showSubscription = false">取消</AppButton>
        <AppButton variant="primary" type="submit" :loading="importing">解析并导入</AppButton>
      </div>
    </form>
  </AppModal>

  <AppModal :model-value="showDelete" title="删除代理？" :subtitle="deleteTarget?.name" :close-on-backdrop="false"
    @update:model-value="(open) => { if (!deleting) showDelete = open }">
    <p>删除后无法撤销。若该代理仍绑定账号，请先进入账号详情解除绑定。</p>
    <p v-if="deleteError" class="notice bad delete-error" role="alert">{{ deleteError }}</p>
    <template #footer>
      <AppButton :disabled="deleting" @click="showDelete = false">取消</AppButton>
      <AppButton variant="danger" :loading="deleting" @click="remove">删除代理</AppButton>
    </template>
  </AppModal>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useDialog, useMessage } from '@/feedback'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import AppModal from '@/components/AppModal.vue'
import AppSwitch from '@/components/AppSwitch.vue'
import DeskFilters from '@/components/admin/DeskFilters.vue'
import DeskState from '@/components/admin/DeskState.vue'
import ListSortBar from '@/components/admin/ListSortBar.vue'
import SortHeader from '@/components/admin/SortHeader.vue'
import Icon from '@/components/Icon.vue'
import { apiDelete, apiGet, apiPatch, apiPost, ApiError } from '@/api/client'
import { type AdminProxy, type ProxyStatus, type ProxySubscriptionResult, type ProxyTestResult, proxyEndpoint, proxySchemeLabel } from '@/api/proxyTypes'
import type { Paged } from '@/api/types'
import { csvFilename, downloadCsv } from '@/utils/csvExport'
import { useLatest } from '@/utils/useLatest'
import { useListSort } from '@/utils/useListSort'
import { useQueryFilters } from '@/utils/useQueryFilters'
import { nameSummary, runBulk, useSelection } from '@/utils/useSelection'

const message = useMessage()
const dialog = useDialog()
const size = 20
const page = ref(1)
const total = ref(0)
const pages = computed(() => Math.max(1, Math.ceil(total.value / size)))
const rows = ref<AdminProxy[]>([])
const { loading, run } = useLatest(true)
const listError = ref('')
const status = ref('')
useQueryFilters({ status })
if (status.value !== 'active' && status.value !== 'disabled') status.value = ''
const STATUS_FILTERS = [
  { label: '全部', value: '' },
  { label: '已启用', value: 'active' },
  { label: '已停用', value: 'disabled' },
] as const
const { selected, toggle: toggleSelect, clear: clearSelection, prune: pruneSelection, retainFailed } = useSelection()
const toggling = ref<number | null>(null)
const bulkBusy = ref(false)
const bulkProgress = ref('')
const busy = computed(() => bulkBusy.value || toggling.value !== null)
const testing = ref<number | null>(null)
const testMessages = ref<Record<number, { tone: 'ok' | 'bad'; text: string }>>({})
const showEditor = ref(false)
const editing = ref<AdminProxy | null>(null)
const saving = ref(false)
const formError = ref('')
const showDelete = ref(false)
const deleteTarget = ref<AdminProxy | null>(null)
const deleting = ref(false)
const deleteError = ref('')
const proxyTitle = ref<HTMLElement | null>(null)
const showSubscription = ref(false)
const subscriptionUrl = ref('')
const importing = ref(false)
const subscriptionError = ref('')

type AuthMode = 'keep' | 'none' | 'replace'
function makeDraft(proxy?: AdminProxy) {
  return {
    name: proxy?.name ?? '', scheme: proxy?.scheme ?? 'socks5',
    host: proxy?.host ?? '', port: proxy ? String(proxy.port) : '',
    status: (proxy?.status ?? 'active') as ProxyStatus, note: proxy?.note ?? '',
    auth: (proxy?.has_auth ? 'keep' : 'none') as AuthMode, username: '', password: '',
  }
}
const draft = ref(makeDraft())

function errorText(err: unknown, fallback: string) {
  return err instanceof ApiError ? err.message : fallback
}

async function load(target: number) {
  listError.value = ''
  await run(async (signal) => {
    let data = await apiGet<Paged<AdminProxy>>('/admin/proxies',
      { page: target, size, status: status.value || undefined }, { signal })
    const lastPage = Math.max(1, Math.ceil(data.total / size))
    if (target > lastPage) {
      data = await apiGet<Paged<AdminProxy>>('/admin/proxies',
        { page: lastPage, size, status: status.value || undefined }, { signal })
    }
    page.value = data.page
    total.value = data.total
    rows.value = data.items
    pruneSelection(rows.value.map((proxy) => proxy.id))
  }, (err) => { listError.value = errorText(err, '加载代理清单失败') })
}

function setStatus(value: string) {
  if (busy.value || value === status.value) return
  status.value = value
  rows.value = []
  clearSelection()
  void load(1)
}

/** 行内启停：乐观 patch + undo，失败回滚。筛选下不立刻移除行，给撤销留机会。 */
async function toggleStatus(proxy: AdminProxy, next: ProxyStatus, withUndo = true, quiet = false): Promise<boolean> {
  if (busy.value && withUndo) return false
  const row = rows.value.find((item) => item.id === proxy.id)
  const previous = row?.status ?? proxy.status
  if (previous === next) return true
  if (row) row.status = next
  toggling.value = proxy.id
  try {
    const data = await apiPatch<AdminProxy>(`/admin/proxies/${proxy.id}`, { status: next })
    if (row) Object.assign(row, data)
    delete testMessages.value[proxy.id]
    const text = next === 'active' ? `已启用代理「${proxy.name}」` : `已停用代理「${proxy.name}」，绑定账号将无法连接且不会直连`
    if (withUndo) message.undo(text, async () => { await toggleStatus(proxy, previous, false) })
    else if (!quiet) message.success(text)
    return true
  } catch (err) {
    if (row) row.status = previous
    if (!quiet) message.error(errorText(err, '修改代理状态失败'))
    return false
  } finally {
    toggling.value = null
  }
}

function bulkTargets(next: ProxyStatus) {
  return rows.value.filter((proxy) => selected.has(proxy.id) && proxy.status !== next)
}

function confirmBulkDisable() {
  const targets = bulkTargets('disabled')
  if (busy.value || !targets.length) return
  dialog.warning({
    title: `批量停用 ${targets.length} 个代理？`,
    content: `将停用：${nameSummary(targets.map((proxy) => proxy.name))}。绑定这些代理的账号将无法连接 KiteSim，且不会改为直连。`,
    positiveText: `停用 ${targets.length} 个`,
    negativeText: '保留启用',
    onPositiveClick: () => { void bulkToggle('disabled') },
  })
}

async function bulkToggle(next: ProxyStatus) {
  const targets = bulkTargets(next)
  if (busy.value || !targets.length) return
  bulkBusy.value = true
  const verb = next === 'active' ? '启用' : '停用'
  try {
    const { ok, failed } = await runBulk(targets, async (proxy) => {
      const row = rows.value.find((item) => item.id === proxy.id)
      const previous = row?.status ?? proxy.status
      if (row) row.status = next
      try {
        const data = await apiPatch<AdminProxy>(`/admin/proxies/${proxy.id}`, { status: next })
        if (row) Object.assign(row, data)
        delete testMessages.value[proxy.id]
        return true
      } catch {
        if (row) row.status = previous
        return false
      }
    }, (done, count) => { bulkProgress.value = `${verb}中 ${done}/${count}` })
    retainFailed(failed.map((proxy) => proxy.id))
    if (failed.length) {
      message.warning(`已${verb} ${ok.length} 个，失败 ${failed.length} 个（${nameSummary(failed.map((proxy) => proxy.name), 3)}），失败项已保留选中`)
    } else {
      const previous: ProxyStatus = next === 'active' ? 'disabled' : 'active'
      message.undo(`已批量${verb} ${ok.length} 个代理`, async () => {
        let restored = 0
        for (const proxy of ok) if (await toggleStatus(proxy, previous, false, true)) restored++
        if (restored === ok.length) message.success(`已撤销批量${verb}`)
        else message.warning(`撤销完成 ${restored}/${ok.length} 个，其余请手动处理`)
      })
    }
  } finally {
    bulkProgress.value = ''
    bulkBusy.value = false
  }
}

function confirmBulkDelete() {
  const targets = rows.value.filter((proxy) => selected.has(proxy.id))
  if (busy.value || !targets.length) return
  dialog.warning({
    title: `批量删除 ${targets.length} 个代理？`,
    content: `将删除：${nameSummary(targets.map((proxy) => proxy.name))}。删除后无法撤销；若仍绑定账号，请先到账号详情解除绑定。`,
    positiveText: `删除 ${targets.length} 个`,
    negativeText: '保留代理',
    onPositiveClick: () => { void bulkDelete(targets) },
  })
}

/** 批量删除：乐观移除全部目标，逐个 DELETE，失败的按原位置恢复并保留选中。不可逆，无 undo。 */
async function bulkDelete(targets: AdminProxy[]) {
  if (busy.value || !targets.length) return
  bulkBusy.value = true
  const removed = targets.map((proxy) => ({ proxy, index: rows.value.findIndex((item) => item.id === proxy.id) }))
  const ids = new Set(targets.map((proxy) => proxy.id))
  rows.value = rows.value.filter((proxy) => !ids.has(proxy.id))
  try {
    const { ok, failed } = await runBulk(targets, async (proxy) => {
      try {
        await apiDelete(`/admin/proxies/${proxy.id}`)
        delete testMessages.value[proxy.id]
        return true
      } catch {
        return false
      }
    }, (done, count) => { bulkProgress.value = `删除中 ${done}/${count}` })
    for (const { proxy, index } of removed.filter(({ proxy }) => failed.includes(proxy))) {
      rows.value.splice(Math.min(Math.max(index, 0), rows.value.length), 0, proxy)
    }
    total.value = Math.max(0, total.value - ok.length)
    retainFailed(failed.map((proxy) => proxy.id))
    if (failed.length) {
      message.warning(`已删除 ${ok.length} 个，失败 ${failed.length} 个（${nameSummary(failed.map((proxy) => proxy.name), 3)}），失败项已恢复并保留选中`)
    } else if (ok.length) message.success(`已批量删除 ${ok.length} 个代理`)
    if (!rows.value.length && total.value > 0) await load(Math.min(page.value, pages.value))
  } finally {
    bulkProgress.value = ''
    bulkBusy.value = false
  }
}

function openEditor(proxy?: AdminProxy) {
  editing.value = proxy ?? null
  draft.value = makeDraft(proxy)
  formError.value = ''
  showEditor.value = true
}

function openSubscription() {
  subscriptionUrl.value = ''
  subscriptionError.value = ''
  showSubscription.value = true
}

async function importSubscription() {
  if (importing.value) return
  const url = subscriptionUrl.value.trim()
  if (!/^https?:\/\//i.test(url)) {
    subscriptionError.value = '请输入 http(s) 订阅地址。'
    return
  }
  importing.value = true
  subscriptionError.value = ''
  try {
    const result = await apiPost<ProxySubscriptionResult>('/admin/proxies/subscription', { url })
    showSubscription.value = false
    const parts = [`已导入 ${result.imported} 个代理`]
    if (result.skipped) parts.push(`跳过 ${result.skipped} 个`)
    if (result.unsupported) parts.push(`其中 ${result.unsupported} 个协议不受支持`)
    message.success(parts.join('，'))
    await load(1)
  } catch (err) {
    subscriptionError.value = errorText(err, '订阅解析失败，请检查地址和内容。')
  } finally {
    importing.value = false
  }
}

function clearCredentials() {
  draft.value.username = ''
  draft.value.password = ''
}
watch(showEditor, (open) => { if (!open) clearCredentials() }, { flush: 'sync' })
watch(() => draft.value.auth, (mode) => { if (mode !== 'replace') clearCredentials() }, { flush: 'sync' })

async function save() {
  if (saving.value) return
  formError.value = ''
  const entry = draft.value
  const port = Number(entry.port)
  if (!/^\d+$/.test(entry.port) || !Number.isInteger(port) || port < 1 || port > 65535) {
    formError.value = '端口须为 1–65535 之间的整数。'
    return
  }
  if (!entry.name.trim() || !entry.host.trim()) {
    formError.value = '请填写名称和主机。'
    return
  }
  if (entry.auth === 'replace' && (!entry.username.trim() || !entry.password.trim())) {
    formError.value = '请同时填写用户名和密码。'
    return
  }
  const target = editing.value
  const name = entry.name.trim()
  const host = entry.host.trim()
  const note = entry.note.trim() || null
  const request = {
    ...(!target || target.name !== name ? { name } : {}),
    ...(!target || target.scheme !== entry.scheme ? { scheme: entry.scheme } : {}),
    ...(!target || target.host !== host ? { host } : {}),
    ...(!target || target.port !== port ? { port } : {}),
    ...(!target || target.status !== entry.status ? { status: entry.status } : {}),
    ...(!target || target.note !== note ? { note } : {}),
    ...(entry.auth === 'replace' ? { username: entry.username, password: entry.password }
      : entry.auth === 'none' && target?.has_auth ? { username: null, password: null } : {}),
  }
  saving.value = true
  try {
    if (target) {
      // 用 PATCH 返回局部 patch 行，不整表重拉丢滚动/选择。
      const data = await apiPatch<AdminProxy>(`/admin/proxies/${target.id}`, request)
      const row = rows.value.find((item) => item.id === target.id)
      if (row) Object.assign(row, data)
      delete testMessages.value[target.id]
    } else {
      const data = await apiPost<AdminProxy>('/admin/proxies', request)
      if (!status.value || status.value === data.status) {
        total.value++
        if (page.value === 1) {
          rows.value = [data, ...rows.value].slice(0, size)
        }
      }
    }
    showEditor.value = false
    message.success(target ? '已保存代理配置' : '已新增代理')
  } catch (err) {
    formError.value = errorText(err, '保存代理失败')
  } finally {
    saving.value = false
  }
}

function confirmDelete(proxy: AdminProxy) {
  deleteTarget.value = proxy
  deleteError.value = ''
  showDelete.value = true
}

async function remove() {
  const target = deleteTarget.value
  if (!target || deleting.value) return
  deleting.value = true
  deleteError.value = ''
  try {
    await apiDelete(`/admin/proxies/${target.id}`)
    delete testMessages.value[target.id]
    rows.value = rows.value.filter((item) => item.id !== target.id)
    total.value = Math.max(0, total.value - 1)
    pruneSelection(rows.value.map((proxy) => proxy.id))
    showDelete.value = false
    message.success('代理已删除')
    // 本页删空但还有其他页时才补拉一页，避免停在假空状态。
    if (!rows.value.length && total.value > 0) await load(Math.min(page.value, pages.value))
    if (document.activeElement === document.body) proxyTitle.value?.focus({ preventScroll: true })
  } catch (err) {
    deleteError.value = errorText(err, '删除代理失败')
  } finally {
    deleting.value = false
  }
}

// 服务端分页（20/页）：排序只作用于本页，UI 已标注「本页排序」。
const sort = useListSort(
  { name: 'asc', status: 'asc', host: 'asc', port: 'asc' },
  { name: '名称', status: '状态', host: '主机', port: '端口' },
)
const sortedRows = sort.sorted(rows, {
  name: (proxy) => proxy.name,
  status: (proxy) => (proxy.status === 'active' ? '已启用' : '已停用'),
  host: (proxy) => proxy.host,
  port: (proxy) => proxy.port,
})
const activeRows = computed(() => rows.value.filter((proxy) => proxy.status === 'active'))
const batchTesting = ref(false)
const batchProgress = ref('')

function exportCsv() {
  // 行数据本身不含凭据（只有 has_auth），导出同样不带用户名/密码。
  downloadCsv(csvFilename('proxies'),
    ['名称', '协议', '主机', '端口', '状态', '已配置认证', '备注', '创建时间', '代理 ID'],
    sortedRows.value.map((proxy) => [
      proxy.name, proxySchemeLabel(proxy), proxy.host, proxy.port,
      proxy.status === 'active' ? '已启用' : '已停用', proxy.has_auth ? '是' : '否',
      proxy.note, proxy.created_at, proxy.id,
    ]))
  message.success(`已导出本页 ${sortedRows.value.length} 个代理`)
}

async function runTest(proxy: AdminProxy): Promise<boolean> {
  delete testMessages.value[proxy.id]
  try {
    const result = await apiPost<ProxyTestResult>(`/admin/proxies/${proxy.id}/test`)
    testMessages.value[proxy.id] = result.ok
      ? { tone: 'ok', text: '测试成功：可以通过此代理连接 KiteSim。' }
      : { tone: 'bad', text: `测试失败：${result.error}` }
    return result.ok
  } catch (err) {
    testMessages.value[proxy.id] = { tone: 'bad', text: errorText(err, '测试连接失败') }
    return false
  }
}

async function testProxy(proxy: AdminProxy) {
  if (testing.value !== null || batchTesting.value || proxy.status !== 'active') return
  testing.value = proxy.id
  try {
    await runTest(proxy)
  } finally {
    testing.value = null
  }
}

/** 批量测试复用单条 test 接口，逐条串行执行（避免同时打满上游），失败逐条留在行内并汇总。 */
async function testAllActive() {
  if (batchTesting.value || testing.value !== null || !activeRows.value.length) return
  const targets = [...activeRows.value]
  batchTesting.value = true
  let ok = 0
  const failed: string[] = []
  try {
    for (const [index, proxy] of targets.entries()) {
      batchProgress.value = `${index + 1}/${targets.length}`
      testing.value = proxy.id
      if (await runTest(proxy)) ok++
      else failed.push(proxy.name)
    }
  } finally {
    testing.value = null
    batchTesting.value = false
    batchProgress.value = ''
  }
  if (failed.length) message.warning(`批量测试完成：${ok} 个成功，${failed.length} 个失败（${failed.join('、')}）`)
  else message.success(`批量测试完成：${ok} 个代理全部连通`)
}

onMounted(() => { void load(1) })
</script>

<style scoped>
.proxy-sheet {
  --proxy-pad: clamp(14px, 2vw, 24px);
  --proxy-columns: minmax(0, 1.4fr) minmax(96px, .85fr) minmax(0, 1.2fr);
  container-type: inline-size; min-width: 0; background: var(--surface);
  border: 1px solid var(--line); border-radius: var(--r-lg, 12px);
}
.proxy-head, .proxy-pager, .proxy-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 9px; }
.proxy-head, .proxy-pager { justify-content: space-between; gap: 12px 16px; padding: 14px var(--proxy-pad); }
.proxy-head h2 { margin-top: 3px; }
.intro { margin-top: 5px; }
.proxy-filters { display: flex; align-items: center; flex-wrap: wrap; gap: 2px 10px; padding-inline: var(--proxy-pad); border-bottom: 1px solid var(--line); }
.list-error { margin: 10px var(--proxy-pad); align-items: center; justify-content: space-between; }
.bulk-bar {
  display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 6px 14px;
  margin: 10px var(--proxy-pad); padding: 8px 12px;
  border: 1px solid var(--line-strong); border-radius: var(--r-md, 10px); background: var(--acc-soft);
  font-size: var(--fs-13, 13px);
}
.danger-action { color: var(--bad); }
.proxy-row.selected { background: var(--acc-soft); }
.identity { display: flex; align-items: flex-start; gap: 8px; min-width: 0; }
.identity-main { min-width: 0; }
.row-check { display: inline-flex; align-items: center; min-height: 40px; padding-inline: 2px; cursor: pointer; }
.row-check input { width: 18px; height: 18px; accent-color: var(--acc); cursor: pointer; }
.proxy-meta { display: flex; align-items: center; flex-wrap: wrap; gap: 2px 6px; }
.proxy-columns, .proxy-row { display: grid; grid-template-columns: var(--proxy-columns); gap: 8px 12px; padding-inline: var(--proxy-pad); }
.proxy-columns { padding-block: 8px; background: var(--bg); border-block: 1px solid var(--line); }
.proxy-row { align-items: start; padding-block: 13px; overflow-wrap: anywhere; }
.proxy-row + .proxy-row, .proxy-pager { border-top: 1px solid var(--line); }
.identity h3 { font-size: var(--fs-15, 15px); }
.ref-id { margin-inline-start: 4px; font-weight: 400; }
.auth-state, .endpoint, .row-note { margin-top: 4px; }
.scheme-tag { display: inline-block; margin-right: 5px; padding: 1px 5px; border-radius: var(--r-xs); background: var(--acc-soft); color: var(--acc); font-size: var(--fs-10); font-weight: 700; letter-spacing: .04em; }
.intro, .proxy-meta, .endpoint, .row-note, .ref-id, .proxy-pager, .form-hint { font-size: var(--fs-13, 13px); }
.test-result { grid-column: 1 / -1; }
.proxy-tools {
  display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 2px 12px;
  padding: 4px var(--proxy-pad); font-size: var(--fs-12, 12px);
}
.sort-bar-wrap { display: none; padding: 8px var(--proxy-pad); border-bottom: 1px solid var(--line); }
.proxy-form { display: grid; gap: 12px; }
.endpoint-grid { grid-template-columns: minmax(0, 2fr) minmax(90px, 1fr); }
.delete-error { margin-top: 10px; }
@container (max-width: 610px) {
  .proxy-columns { display: none; }
  .sort-bar-wrap { display: block; }
  /* 单列堆叠：状态 pill+开关+认证与身份同行会把名称/主机挤到逐字断行。 */
  .proxy-row { grid-template-columns: minmax(0, 1fr); }
  .proxy-list { border-top: 1px solid var(--line); }
  .proxy-meta { justify-content: flex-start; }
  .row-actions { grid-column: 1 / -1; }
}
@media (pointer: coarse) { .proxy-actions .btn, .row-check { min-height: 44px; } }
</style>

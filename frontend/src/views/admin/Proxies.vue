<template>
  <section class="proxy-sheet" aria-labelledby="proxy-title" :aria-busy="loading">
    <header class="proxy-head">
      <div>
        <p class="eyebrow">PROXY / KITESIM</p>
        <h2 id="proxy-title" ref="proxyTitle" class="section-title" tabindex="-1">代理清单</h2>
        <p class="faint intro">SOCKS5 或 HTTP(S) 出口；在账号详情中绑定。连接失败时不会改为直连。</p>
      </div>
      <div class="proxy-actions">
        <AppButton size="sm" variant="outline" :loading="loading" @click="load(page)">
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

    <DeskState v-if="listError" kind="error" title="无法读取代理清单" :hint="listError">
      <template #action><AppButton size="sm" variant="outline" @click="load(page)">重试</AppButton></template>
    </DeskState>
    <DeskState v-else-if="loading && !rows.length" kind="loading" icon="clock" title="正在读取代理…" />
    <DeskState v-else-if="!rows.length" icon="server" title="尚无代理" hint="新增或订阅导入 SOCKS5 / HTTP(S) 代理，再到账号详情中绑定。" />
    <template v-else>
      <div class="proxy-columns eyebrow" aria-hidden="true"><span>代理 / 地址</span><span>状态 / 认证</span><span>操作</span></div>
      <ul class="proxy-list" role="list">
        <li v-for="proxy in rows" :key="proxy.id" class="proxy-row">
          <div class="identity">
            <h3>{{ proxy.name }} <span class="faint mono ref-id">#{{ proxy.id }}</span></h3>
            <p class="faint mono endpoint"><span class="scheme-tag">{{ proxySchemeLabel(proxy) }}</span> {{ proxyEndpoint(proxy) }}</p>
            <p v-if="proxy.note" class="faint row-note">{{ proxy.note }}</p>
          </div>
          <div class="proxy-meta">
            <span class="pill" :class="proxy.status === 'active' ? 'ok' : 'mute'">
              <span class="dot" aria-hidden="true" />{{ proxy.status === 'active' ? '已启用' : '已停用' }}
            </span>
            <p class="faint auth-state">{{ proxy.has_auth ? '已配置认证' : '无需认证' }}</p>
          </div>
          <div class="proxy-actions row-actions">
            <AppButton size="sm" variant="outline" :loading="testing === proxy.id"
              :disabled="testing !== null || proxy.status !== 'active'" :aria-label="`测试 ${proxy.name} 连通性`"
              @click="testProxy(proxy)">{{ testing === proxy.id ? '测试中…' : '测试连通' }}</AppButton>
            <AppButton size="sm" aria-haspopup="dialog" :disabled="testing === proxy.id"
              :aria-label="`编辑代理 ${proxy.name}`" @click="openEditor(proxy)">编辑</AppButton>
            <AppButton size="sm" variant="danger" aria-haspopup="dialog" :disabled="testing === proxy.id"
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
          <AppButton size="sm" variant="outline" :disabled="loading || page <= 1" @click="load(page - 1)">上一页</AppButton>
          <AppButton size="sm" variant="outline" :disabled="loading || page >= pages" @click="load(page + 1)">下一页</AppButton>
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
          <select id="proxy-scheme" v-model="draft.scheme" class="proxy-select" :disabled="saving">
            <option value="socks5">SOCKS5</option>
            <option value="http">HTTP</option>
            <option value="https">HTTPS</option>
          </select>
        </div>
        <div class="form-field">
          <label for="proxy-status">状态</label>
          <select id="proxy-status" v-model="draft.status" class="proxy-select" :disabled="saving">
            <option value="active">启用</option>
            <option value="disabled">停用</option>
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
          <select id="proxy-auth" v-model="draft.auth" class="proxy-select" :disabled="saving">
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
        <label for="proxy-note">备注（可选）</label>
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
    <p>删除后无法撤销。若该代理仍绑定账号，请先进入账号详情解绑。</p>
    <p v-if="deleteError" class="notice bad delete-error" role="alert">{{ deleteError }}</p>
    <template #footer>
      <AppButton :disabled="deleting" @click="showDelete = false">取消</AppButton>
      <AppButton variant="danger" :loading="deleting" @click="remove">删除代理</AppButton>
    </template>
  </AppModal>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useMessage } from 'naive-ui'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import AppModal from '@/components/AppModal.vue'
import DeskState from '@/components/admin/DeskState.vue'
import Icon from '@/components/Icon.vue'
import { apiDelete, apiGet, apiPatch, apiPost, ApiError } from '@/api/client'
import { type AdminProxy, type ProxyStatus, type ProxySubscriptionResult, type ProxyTestResult, proxyEndpoint, proxySchemeLabel } from '@/api/proxyTypes'
import type { Paged } from '@/api/types'

const message = useMessage()
const size = 20
const page = ref(1)
const total = ref(0)
const pages = computed(() => Math.max(1, Math.ceil(total.value / size)))
const rows = ref<AdminProxy[]>([])
const loading = ref(false)
const listError = ref('')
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
let listVersion = 0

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
  const version = ++listVersion
  loading.value = true
  listError.value = ''
  try {
    const data = await apiGet<Paged<AdminProxy>>('/admin/proxies', { page: target, size })
    if (version !== listVersion) return
    const lastPage = Math.max(1, Math.ceil(data.total / size))
    if (target > lastPage) { await load(lastPage); return }
    page.value = data.page
    total.value = data.total
    rows.value = data.items
  } catch (err) {
    if (version === listVersion) listError.value = errorText(err, '加载代理清单失败')
  } finally {
    if (version === listVersion) loading.value = false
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
      await apiPatch<AdminProxy>(`/admin/proxies/${target.id}`, request)
      delete testMessages.value[target.id]
    } else await apiPost<AdminProxy>('/admin/proxies', request)
    showEditor.value = false
    message.success(target ? '已保存代理配置' : '已新增代理')
    await load(target ? page.value : 1)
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
    showDelete.value = false
    message.success('代理已删除')
    await load(page.value)
    if (document.activeElement === document.body) proxyTitle.value?.focus({ preventScroll: true })
  } catch (err) {
    deleteError.value = errorText(err, '删除代理失败')
  } finally {
    deleting.value = false
  }
}

async function testProxy(proxy: AdminProxy) {
  if (testing.value !== null || proxy.status !== 'active') return
  testing.value = proxy.id
  delete testMessages.value[proxy.id]
  try {
    const result = await apiPost<ProxyTestResult>(`/admin/proxies/${proxy.id}/test`)
    testMessages.value[proxy.id] = result.ok
      ? { tone: 'ok', text: '测试成功：可以通过此代理连接 KiteSim。' }
      : { tone: 'bad', text: `测试失败：${result.error}` }
  } catch (err) {
    testMessages.value[proxy.id] = { tone: 'bad', text: errorText(err, '测试连接失败') }
  } finally {
    testing.value = null
  }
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
.proxy-form { display: grid; gap: 12px; }
.field-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.endpoint-grid { grid-template-columns: minmax(0, 2fr) minmax(90px, 1fr); }
.form-field { display: grid; gap: 4px; min-width: 0; }
.form-field label { font-size: var(--fs-13, 13px); font-weight: 600; color: var(--ink-2); }
.proxy-select {
  width: 100%; min-width: 0; min-height: 44px; padding: 0 11px;
  border: 1px solid var(--control-line); border-radius: var(--r-sm);
  background: var(--surface); color: var(--ink-1); font-size: var(--fs-13, 13px);
}
.form-actions { justify-content: flex-end; border-top: 1px solid var(--line); padding-top: 10px; }
.delete-error { margin-top: 10px; }
@container (max-width: 610px) {
  .proxy-columns { display: none; }
  .proxy-row { grid-template-columns: minmax(0, 1fr) minmax(68px, auto); }
  .proxy-list { border-top: 1px solid var(--line); }
  .proxy-meta { text-align: end; }
  .row-actions { grid-column: 1 / -1; }
}
@media (pointer: coarse) { .proxy-actions .btn { min-height: 44px; } }
</style>

<template>
  <div class="account-registry">
    <section class="account-sheet" aria-labelledby="account-registry-title" :aria-busy="loading">
      <header class="account-head">
        <div>
          <p class="eyebrow">ACCOUNT REGISTRY</p>
          <h2 id="account-registry-title" class="section-title">账号清单</h2>
        </div>
        <div class="account-actions">
          <AppButton size="sm" variant="outline" :loading="loading" @click="load()">
            <template #icon><Icon name="refresh" :size="15" /></template>刷新
          </AppButton>
          <AppButton size="sm" variant="primary" @click="openManual">
            <template #icon><Icon name="userPlus" :size="15" /></template>手动添加
          </AppButton>
          <AppButton size="sm" variant="outline" @click="openRegister">一键注册</AppButton>
        </div>
      </header>
      <div class="account-filters">
        <form class="search-form" role="search" @submit.prevent="applySearch">
          <AppInput v-model="q" icon="search" type="search" placeholder="搜索邮箱或备注" aria-label="搜索邮箱或备注" />
          <AppButton type="submit" size="sm" variant="outline">搜索</AppButton>
        </form>
        <DeskFilters :model-value="status" :options="ACCOUNT_STATUS_FILTERS" label="按账号状态筛选" @update:model-value="setStatus" />
      </div>
      <p v-if="!loading && !error" class="result-count faint" role="status">
        显示 <strong class="mono">{{ accounts.length }}</strong> / <strong class="mono">{{ total }}</strong> 个账号
        <template v-if="appliedQuery"> · 搜索「{{ appliedQuery }}」</template>
        <template v-if="lastUpdated"> · 上次更新 <span class="mono">{{ clockTime(lastUpdated) }}</span></template>
        <template v-if="refreshing"> · 正在更新…</template>
      </p>
      <DeskState v-if="error" kind="error" title="无法读取账号池" :hint="error">
        <template #action><AppButton variant="outline" size="sm" @click="load()">重试</AppButton></template>
      </DeskState>
      <DeskState v-else-if="loading && !accounts.length" kind="loading" icon="clock" title="正在读取账号…" />
      <DeskState v-else-if="!accounts.length" :icon="status || appliedQuery ? 'search' : 'users'" :title="status || appliedQuery ? '没有匹配的账号' : '尚无账号'" :hint="status || appliedQuery ? '可以清除筛选后重试。' : '可先手动添加已有账号，或使用清单上方的一键注册。'">
        <template v-if="status || appliedQuery" #action><AppButton variant="outline" size="sm" @click="clearFilters">清除筛选</AppButton></template>
      </DeskState>

      <template v-if="accounts.length">
        <div class="account-columns eyebrow" aria-hidden="true"><span>账号 / 状态</span><span>最近登录 / 保活</span><span>操作</span></div>
        <ul class="account-list" role="list">
          <li v-for="a in accounts" :key="a.id" class="account-row">
            <div class="account-id">
              <button type="button" class="account-link mono" aria-haspopup="dialog" :aria-label="`查看账号 ${a.email} 的详情`" @click="openDetail(a.id, a.email)">{{ a.email }}</button>
              <div class="account-tags">
                <span class="faint mono">#{{ a.id }}</span>
                <StatusTag :status="a.status" />
                <span v-if="a.has_password" class="faint">已存密码</span>
                <span v-if="a.has_token" class="faint">已存 Token</span>
                <span class="faint">{{ a.proxy_id == null ? '直连' : (a.proxy_name || `代理 #${a.proxy_id}`) }}</span>
                <span class="faint">{{ a.numbers_count || 0 }} 个号码</span>
              </div>
              <p v-if="a.note" class="faint account-note">备注：{{ a.note }}</p>
            </div>
            <div class="account-status">
              <div class="activity-fields faint">
                <span>余额 <strong class="mono">{{ a.balance ?? '—' }}</strong></span>
                <span>登录 <strong class="mono">{{ shortTime(a.last_login_at) }}</strong></span>
                <span>保活 <strong class="mono">{{ shortTime(a.next_keepalive_at) }}</strong></span>
              </div>
              <p v-if="a.register_state !== 'none'" class="registration">
                <span>注册：{{ registerLabel(a.register_state) }}</span>
                <span v-if="registerProgress(a.register_state) > 0" class="faint mono">{{ registerProgress(a.register_state) }}/{{ REGISTER_STEPS.length }}</span>
              </p>
              <p v-if="a.last_error" class="row-error"><Icon name="alert" :size="14" /><span>最近错误：{{ a.last_error }}</span></p>
            </div>
            <div class="account-actions list-actions">
              <AppButton size="sm" variant="outline" :loading="busy === `sync:${a.id}`" :disabled="!!busy" :aria-label="`同步 ${a.email} 的号码`" @click="sync(a)">同步号码</AppButton>
              <AppButton size="sm" variant="ghost" :loading="busy === `relogin:${a.id}`" :disabled="!!busy" @click="relogin(a)">重新登录</AppButton>
              <AppButton size="sm" variant="ghost" aria-haspopup="dialog" @click="openDetail(a.id, a.email)">详情与管理</AppButton>
            </div>
          </li>
        </ul>
      </template>
    </section>

    <AppModal :model-value="showDetail" title="账号详情" :subtitle="detailEmail" wide
      :close-on-backdrop="!proxySaving" @update:model-value="(open) => { if (!proxySaving) showDetail = open }">
      <DeskState v-if="detailLoading" kind="loading" icon="clock" title="正在读取账号资料…" />
      <DeskState v-else-if="detailError" kind="error" title="无法读取账号资料" :hint="detailError">
        <template #action><AppButton variant="outline" size="sm" @click="openDetail(detailId, detailEmail)">重试</AppButton></template>
      </DeskState>
      <div v-else-if="detail" class="detail">
        <header class="detail-summary">
          <div class="account-tags">
            <StatusTag :status="detail.status" />
            <span class="mono faint">#{{ detail.id }}</span>
            <span v-if="detail.kitesim_user_id" class="faint">UID <span class="mono">{{ detail.kitesim_user_id }}</span></span>
          </div>
          <dl class="detail-stats">
            <div><dt>账号余额</dt><dd class="mono">{{ detail.balance ?? '—' }}</dd></div>
            <div><dt>最近登录</dt><dd class="mono">{{ shortTime(detail.last_login_at) }}</dd></div>
            <div><dt>下次保活</dt><dd class="mono">{{ shortTime(detail.next_keepalive_at) }}</dd></div>
          </dl>
          <p v-if="detail.last_error" class="notice bad" role="alert">{{ detail.last_error }}</p>
          <div class="account-actions">
            <AppButton variant="primary" size="sm" :loading="busy === `sync:${detail.id}`" :disabled="!!busy || proxySaving" @click="sync(detail)">同步号码</AppButton>
            <AppButton variant="outline" size="sm" :loading="busy === `relogin:${detail.id}`" :disabled="!!busy || proxySaving" @click="relogin(detail)">重新登录</AppButton>
            <AppButton variant="outline" size="sm" :loading="busy === `verify:${detail.id}`" :disabled="!!busy || proxySaving" @click="verify(detail)">验证 Token</AppButton>
            <AppButton variant="ghost" size="sm" @click="openPassword(detail)">
              <template #icon><Icon name="eye" :size="15" /></template>查看密码
            </AppButton>
          </div>
          <p v-if="detailActionResult" class="notice" :class="detailActionTone" :role="detailActionTone === 'bad' ? 'alert' : 'status'">{{ detailActionResult }}</p>
        </header>

        <section class="detail-section" aria-labelledby="account-phone-list">
          <h4 id="account-phone-list">已购号码 <span class="faint mono">{{ detail.numbers.length }}</span></h4>
          <ul v-if="detail.numbers.length" class="related-list" role="list">
            <li v-for="n in detail.numbers" :key="n.id">
              <RouterLink :to="`/admin/numbers/${n.id}`" class="mono related-link" @click="showDetail = false">{{ formatPhone(n.phone_display) }}</RouterLink>
              <StatusTag :status="n.status" />
              <span v-if="n.is_public" class="faint">已公开</span>
              <span v-if="n.expire_at" class="faint mono">{{ shortTime(n.expire_at, 'upstream') }} 到期</span>
            </li>
          </ul>
          <p v-else class="faint">本地没有该账号的已购号码，可使用「同步号码」更新清单。</p>
        </section>

        <form class="detail-section edit-form" @submit.prevent="saveEdit">
          <h4>账号资料</h4>
          <div class="field-grid">
            <div class="form-field"><span>状态</span><AppSelect v-model="edit.status" :options="STATUS_OPTIONS" ariaLabel="账号状态" /></div>
            <div class="form-field"><span>备注</span><AppInput v-model="edit.note" placeholder="可选" aria-label="账号备注" :disabled="saving" /></div>
          </div>
          <div class="account-actions">
            <AppButton type="submit" variant="outline" size="sm" :loading="saving" :disabled="!!busy || proxySaving">保存修改</AppButton>
            <AppButton variant="danger" size="sm" :loading="busy === `delete:${detail.id}`" :disabled="!!busy || saving || proxySaving" @click="confirmRemove(detail)">删除账号</AppButton>
          </div>
          <p v-if="detailSaveError" class="notice bad" role="alert">{{ detailSaveError }}</p>
        </form>

        <form class="detail-section edit-form" aria-labelledby="account-proxy-title" @submit.prevent="saveProxy">
          <h4 id="account-proxy-title">SOCKS5 代理</h4>
          <p v-if="proxyLoadError" class="notice bad" role="alert">{{ proxyLoadError }}</p>
          <div v-if="proxyLoadError" class="account-actions">
            <AppButton size="sm" variant="outline" @click="loadProxyOptions(detail.id, detailVersion)">重试读取代理</AppButton>
          </div>
          <p v-else-if="proxyLoading" class="faint form-hint" role="status">正在读取代理选项…</p>
          <template v-else>
            <div class="form-field">
              <label for="account-proxy-select">账号连接方式</label>
              <select id="account-proxy-select" ref="proxySelect" v-model="selectedProxy" class="proxy-select"
                aria-describedby="account-proxy-help" :disabled="proxySaving || saving || !!busy">
                <option value="">直连（不使用代理）</option>
                <option v-if="unavailableProxy" :value="String(unavailableProxy.id)" disabled>{{ unavailableProxy.label }}</option>
                <option v-for="proxy in proxyOptions" :key="proxy.id" :value="String(proxy.id)">
                  {{ proxy.name }} · #{{ proxy.id }} · {{ proxyEndpoint(proxy) }}
                </option>
              </select>
            </div>
            <p id="account-proxy-help" class="faint form-hint">绑定后，登录、保活、选号、订单和短信均使用该代理。代理不可用时不会自动切换为直连。</p>
            <p v-if="!proxyOptions.length" class="faint form-hint">没有可选的已启用代理。可先前往代理管理启用或添加。</p>
            <div class="account-actions">
              <AppButton type="submit" variant="outline" size="sm" :loading="proxySaving"
                :disabled="saving || !!busy || !proxyChanged">保存代理绑定</AppButton>
              <RouterLink to="/admin/proxies" class="btn btn-ghost btn-sm" @click="showDetail = false">管理代理</RouterLink>
            </div>
          </template>
          <p v-if="proxyFeedback" class="notice" :class="proxyFeedback.tone" :role="proxyFeedback.tone === 'bad' ? 'alert' : 'status'">{{ proxyFeedback.text }}</p>
        </form>
      </div>
    </AppModal>

    <AppModal v-model="showPwd" title="账号密码" :subtitle="pwdTarget?.email">
      <p class="faint form-hint">查看明文密码会记入审计日志，请勿在公共环境展示。</p>
      <DeskState v-if="pwdLoading" kind="loading" title="正在读取密码…" icon="lock" />
      <DeskState v-else-if="pwdError" kind="error" title="无法读取密码" :hint="pwdError">
        <template #action><AppButton variant="outline" size="sm" @click="fetchPassword">重试</AppButton></template>
      </DeskState>
      <dl v-else-if="pwd" class="password-values">
        <div><dt>邮箱</dt><dd class="value-row"><span class="mono">{{ pwd.email }}</span><CopyButton :text="pwd.email" label="复制邮箱" /></dd></div>
        <div><dt>明文密码</dt><dd class="value-row"><strong class="mono">{{ pwd.password }}</strong><CopyButton :text="pwd.password" label="复制密码" /></dd></div>
      </dl>
      <AppButton v-else variant="outline" class="reveal-button" @click="fetchPassword">
        <template #icon><Icon name="eye" :size="15" /></template>显示明文密码
      </AppButton>
      <template #footer><AppButton variant="ghost" @click="showPwd = false">关闭</AppButton></template>
    </AppModal>

    <AppModal :model-value="showManual" title="手动添加账号" subtitle="录入已有邮箱和密码。" :close-on-backdrop="!adding" @update:model-value="(value) => { if (!adding) showManual = value }">
      <form class="account-form" @submit.prevent="doManual">
        <div class="form-field"><span>邮箱</span><AppInput v-model="manual.email" type="email" mono placeholder="name@example.com" aria-label="账号邮箱" :disabled="adding" /></div>
        <div class="form-field"><span>密码</span><AppInput v-if="showManual" v-model="manual.password" type="password" aria-label="账号密码" :disabled="adding" /></div>
        <div class="field-grid manual-grid">
          <div class="form-field"><span>备注（可选）</span><AppInput v-model="manual.note" aria-label="备注" :disabled="adding" /></div>
          <div class="form-field"><span>国家代码</span><AppInput v-model="manual.country" mono placeholder="CA" aria-label="国家代码" :disabled="adding" /></div>
        </div>
        <div class="form-field">
          <label for="manual-proxy">代理（可选）</label>
          <select id="manual-proxy" v-model="manual.proxy_id" class="proxy-select" :disabled="adding || formProxyLoading">
            <option value="">直连（不使用代理）</option>
            <option v-for="proxy in formProxyChoices(manual.proxy_id)" :key="proxy.id" :value="String(proxy.id)">
              {{ proxy.name }} · #{{ proxy.id }} · {{ proxyEndpoint(proxy) }}
            </option>
          </select>
          <p class="faint form-hint">{{ formProxyHint }}</p>
        </div>
        <div class="form-switch">
          <AppSwitch v-model="manual.try_login" ariaLabel="添加后尝试登录" :disabled="adding" />
          <div><strong>添加后尝试登录</strong><p class="faint form-hint">登录成功后，后台会同步该账号的已购号码。</p></div>
        </div>
        <p v-if="manualError" class="notice bad" role="alert">{{ manualError }}</p>
        <div class="form-actions"><AppButton variant="ghost" :disabled="adding" @click="showManual = false">取消</AppButton><AppButton type="submit" variant="primary" :loading="adding">添加账号</AppButton></div>
      </form>
    </AppModal>

    <AppModal :model-value="showRegister" title="一键注册账号" subtitle="提交后进入现有后台任务，可回到账号清单查看进度。" :close-on-backdrop="!registering" @update:model-value="(value) => { if (!registering) showRegister = value }">
      <form class="account-form" @submit.prevent="doRegister">
        <div class="field-grid">
          <div class="form-field"><span>数量（1–5 个）</span><AppNumber v-model="reg.count" :min="1" :max="5" ariaLabel="注册数量" :disabled="registering" /></div>
          <div class="form-field"><span>国家代码</span><AppInput v-model="reg.country" mono placeholder="CA" aria-label="国家代码" :disabled="registering" /></div>
        </div>
        <div class="form-field"><span>密码（可选）</span><AppInput v-if="showRegister" v-model="reg.password" type="password" placeholder="8–15 位，留空自动生成" aria-label="注册密码" :disabled="registering" /></div>
        <div class="form-field"><span>邀请码（可选）</span><AppInput v-model="reg.invite" aria-label="邀请码" :disabled="registering" /></div>
        <div class="form-field">
          <label for="register-proxy">代理（可选）</label>
          <select id="register-proxy" v-model="reg.proxy_id" class="proxy-select" :disabled="registering || formProxyLoading">
            <option value="">直连（不使用代理）</option>
            <option v-for="proxy in formProxyChoices(reg.proxy_id)" :key="proxy.id" :value="String(proxy.id)">
              {{ proxy.name }} · #{{ proxy.id }} · {{ proxyEndpoint(proxy) }}
            </option>
          </select>
          <p class="faint form-hint">{{ formProxyHint }}</p>
        </div>
        <p v-if="registerError" class="notice bad" role="alert">{{ registerError }}</p>
        <div class="form-actions"><AppButton variant="ghost" :disabled="registering" @click="showRegister = false">取消</AppButton><AppButton type="submit" variant="primary" :loading="registering">开始注册</AppButton></div>
      </form>
    </AppModal>

    <AppModal v-model="showRemove" title="删除账号？" :subtitle="removeTarget?.email" :close-on-backdrop="false">
      <p>删除后无法撤销。仍有生效号码的账号不能在此处删除。</p>
      <template #footer>
        <AppButton variant="ghost" @click="showRemove = false">保留账号</AppButton>
        <AppButton variant="danger" :disabled="!!busy || saving" @click="remove">删除账号</AppButton>
      </template>
    </AppModal>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { useMessage } from 'naive-ui'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import AppModal from '@/components/AppModal.vue'
import AppNumber from '@/components/AppNumber.vue'
import AppSelect from '@/components/AppSelect.vue'
import AppSwitch from '@/components/AppSwitch.vue'
import CopyButton from '@/components/CopyButton.vue'
import DeskFilters from '@/components/admin/DeskFilters.vue'
import DeskState from '@/components/admin/DeskState.vue'
import Icon from '@/components/Icon.vue'
import StatusTag from '@/components/StatusTag.vue'
import { apiDelete, apiGet, apiPatch, apiPost, ApiError } from '@/api/client'
import { type AccountProxyBinding, type AdminProxy, proxyEndpoint } from '@/api/proxyTypes'
import type { Account, AccountDetail, AccountPassword, ManualAccountResult, Paged, SyncResult } from '@/api/types'
import { formatPhone } from '@/utils/format'
import { ACCOUNT_STATUS_FILTERS, REGISTER_STEPS, registerLabel, registerProgress } from '@/utils/labels'
import { createVisibilityPoller } from '@/utils/polling'
import { clockTime, shortTime } from '@/utils/time'

const message = useMessage()
const accounts = ref<Account[]>([])
const total = ref(0)
const loading = ref(true)
const error = ref('')
const status = ref('')
const q = ref('')
const appliedQuery = ref('')
const busy = ref<string | null>(null)
const showPwd = ref(false)
const pwdLoading = ref(false)
const pwdError = ref('')
const pwd = ref<AccountPassword | null>(null)
const pwdTarget = ref<Account | null>(null)
const showManual = ref(false)
const adding = ref(false)
const manualError = ref('')
const manual = ref({ email: '', password: '', note: '', country: 'CA', try_login: true, proxy_id: '' })
const showRegister = ref(false)
const registering = ref(false)
const registerError = ref('')
const reg = ref({ count: 1, password: '', invite: '', country: 'CA', proxy_id: '' })
const showDetail = ref(false)
const detailLoading = ref(false)
const detailError = ref('')
const detailSaveError = ref('')
const detailActionResult = ref('')
const detailActionTone = ref<'ok' | 'warn' | 'bad'>('ok')
const detailId = ref<number | null>(null)
const detailEmail = ref('')
const detail = ref<AccountDetail | null>(null)
const edit = ref({ status: 'active', note: '' })
const saving = ref(false)
const proxyBinding = ref<AccountProxyBinding | null>(null)
const proxyOptions = ref<AdminProxy[]>([])
const selectedProxy = ref('')
const proxyLoading = ref(true)
const proxyLoadError = ref('')
const proxySaving = ref(false)
const proxySelect = ref<HTMLSelectElement | null>(null)
const formProxies = ref<AdminProxy[]>([])
const formProxyLoading = ref(false)
const formProxyError = ref('')
const formProxyHint = computed(() => formProxyError.value || (formProxyLoading.value
  ? '正在读取代理清单…' : '选中后，该账号的登录、保活、选号与短信都会走此代理。'))
const proxyFeedback = ref<{ tone: 'ok' | 'bad'; text: string } | null>(null)
const proxyChanged = computed(() => proxyBinding.value !== null &&
  selectedProxy.value !== String(proxyBinding.value.proxy_id ?? ''))
const unavailableProxy = computed(() => {
  const current = proxyBinding.value
  if (!current || current.proxy_id === null || proxyOptions.value.some((proxy) => proxy.id === current.proxy_id)) return null
  const label = current.proxy ? `${current.proxy.name}（已停用）` : '代理不存在'
  return { id: current.proxy_id, label: `${label} · #${current.proxy_id}` }
})
const showRemove = ref(false)
const removeTarget = ref<Account | null>(null)
const STATUS_OPTIONS = ACCOUNT_STATUS_FILTERS.filter((option) => option.value !== '')
let poller: ReturnType<typeof createVisibilityPoller> | undefined
let listVersion = 0
let alive = true
let detailVersion = 0
let pwdVersion = 0
let silentLoading = false
const lastUpdated = ref('')
const refreshing = ref(false)

async function load(silent = false) {
  if (silent && (loading.value || silentLoading)) return
  if (silent) { silentLoading = true; refreshing.value = true }
  else {
    loading.value = true
    error.value = ''
  }
  const version = ++listVersion
  try {
    const data = await apiGet<Paged<Account>>('/admin/accounts', {
      page: 1, size: 100, status: status.value || undefined, q: appliedQuery.value || undefined,
    })
    if (!alive || version !== listVersion) return
    accounts.value = data.items
    total.value = data.total
    error.value = ''
    lastUpdated.value = new Date().toISOString()
  } catch (err) {
    if (!alive || version !== listVersion) return
    if (!silent) error.value = err instanceof ApiError ? err.message : '加载账号失败'
  } finally {
    if (silent) { silentLoading = false; refreshing.value = false }
    else if (alive && version === listVersion) loading.value = false
  }
}

function applySearch() {
  if (appliedQuery.value !== q.value.trim()) accounts.value = []
  appliedQuery.value = q.value.trim()
  void load()
}

function setStatus(value: string) {
  if (status.value === value) return
  status.value = value
  accounts.value = []
  applySearch()
}

function clearFilters() {
  status.value = ''
  q.value = ''
  accounts.value = []
  applySearch()
}

async function openDetail(id: number | null, email: string) {
  if (id === null) return
  const version = ++detailVersion
  detailId.value = id
  detailEmail.value = email
  showDetail.value = true
  detailLoading.value = true
  detailError.value = ''
  detailSaveError.value = ''
  detailActionResult.value = ''
  detail.value = null
  proxyBinding.value = null
  proxyOptions.value = []
  selectedProxy.value = ''
  proxyLoading.value = true
  proxyLoadError.value = ''
  proxyFeedback.value = null
  try {
    const data = await apiGet<AccountDetail>(`/admin/accounts/${id}`)
    if (version !== detailVersion || !showDetail.value) return
    detail.value = data
    edit.value = { status: data.status, note: data.note ?? '' }
    void loadProxyOptions(id, version)
  } catch (err) {
    if (version === detailVersion) detailError.value = err instanceof ApiError ? err.message : '加载账号详情失败'
  } finally {
    if (version === detailVersion) detailLoading.value = false
  }
}

async function loadProxyOptions(id: number, version: number) {
  const isCurrent = () => showDetail.value && detailVersion === version && detail.value?.id === id
  proxyLoading.value = true
  proxyLoadError.value = ''
  try {
    const size = 200
    const params = { size, status: 'active' }
    const [binding, first] = await Promise.all([
      apiGet<AccountProxyBinding>(`/admin/accounts/${id}/proxy`),
      apiGet<Paged<AdminProxy>>('/admin/proxies', { ...params, page: 1 }),
    ])
    if (!isCurrent()) return
    const options = new Map(first.items.map((proxy) => [proxy.id, proxy]))
    for (let page = 2; page <= Math.ceil(first.total / first.size); page++) {
      const next = await apiGet<Paged<AdminProxy>>('/admin/proxies', { ...params, page })
      if (!isCurrent()) return
      for (const proxy of next.items) options.set(proxy.id, proxy)
    }
    if (binding.proxy?.status === 'active') options.set(binding.proxy.id, binding.proxy)
    proxyOptions.value = [...options.values()].sort((a, b) => a.name.localeCompare(b.name) || a.id - b.id)
    proxyBinding.value = binding
    selectedProxy.value = String(binding.proxy_id ?? '')
  } catch (err) {
    if (isCurrent()) proxyLoadError.value = err instanceof ApiError ? err.message : '加载代理失败'
  } finally {
    if (isCurrent()) proxyLoading.value = false
  }
}

async function saveProxy() {
  const account = detail.value
  if (!account || !proxyChanged.value || proxyLoading.value || proxySaving.value || saving.value || busy.value) return
  const version = detailVersion
  const isCurrent = () => showDetail.value && detailVersion === version && detail.value?.id === account.id
  proxySaving.value = true
  proxyFeedback.value = null
  try {
    const binding = await apiPatch<AccountProxyBinding>(`/admin/accounts/${account.id}/proxy`, {
      proxy_id: selectedProxy.value === '' ? null : Number(selectedProxy.value),
    })
    if (isCurrent() && detail.value) {
      proxyBinding.value = binding
      selectedProxy.value = String(binding.proxy_id ?? '')
      detail.value = { ...detail.value, proxy_id: binding.proxy_id }
      proxyFeedback.value = { tone: 'ok', text: binding.proxy_id === null ? '已解绑代理，账号将直接连接。' : '已保存代理绑定。' }
    } else message.success('已保存代理绑定')
    await load()
  } catch (err) {
    const text = err instanceof ApiError ? err.message : '保存代理绑定失败'
    if (isCurrent()) proxyFeedback.value = { tone: 'bad', text }
    else message.error(text)
  } finally {
    proxySaving.value = false
    await nextTick()
    if (isCurrent() && document.activeElement === document.body) proxySelect.value?.focus({ preventScroll: true })
  }
}

async function refreshDetail(id: number) {
  if (!showDetail.value || detail.value?.id !== id) return
  const version = detailVersion
  try {
    const result = await apiGet<AccountDetail>(`/admin/accounts/${id}`)
    if (!showDetail.value || version !== detailVersion || detail.value?.id !== id) return
    if (edit.value.status === detail.value.status) edit.value.status = result.status
    if (edit.value.note === (detail.value.note ?? '')) edit.value.note = result.note ?? ''
    detail.value = result
  } catch {
    // Detail refresh failure does not roll back the completed account action.
  }
}

async function saveEdit() {
  const d = detail.value
  if (!d || saving.value || proxySaving.value || busy.value) return
  const version = detailVersion
  saving.value = true
  detailSaveError.value = ''
  try {
    const updated = await apiPatch<Account>(`/admin/accounts/${d.id}`, {
      status: edit.value.status, note: edit.value.note.trim(),
    })
    if (version === detailVersion && showDetail.value) detail.value = { ...d, ...updated }
    announceAccountAction(d.id, '账号资料已保存', 'ok')
    await load()
  } catch (err) {
    const text = err instanceof ApiError ? err.message : '保存账号资料失败'
    if (version === detailVersion && showDetail.value) detailSaveError.value = text
    else message.error(text)
  } finally {
    saving.value = false
  }
}

function openPassword(a: Account) {
  pwdTarget.value = a
  showPwd.value = true
}

async function fetchPassword() {
  if (!showPwd.value || !pwdTarget.value || pwdLoading.value) return
  const version = ++pwdVersion
  pwdLoading.value = true
  pwdError.value = ''
  try {
    const data = await apiGet<AccountPassword>(`/admin/accounts/${pwdTarget.value.id}/password`)
    if (version === pwdVersion) pwd.value = data
  } catch (err) {
    if (version === pwdVersion) pwdError.value = err instanceof ApiError ? err.message : '读取密码失败'
  } finally {
    if (version === pwdVersion) pwdLoading.value = false
  }
}

watch(showPwd, (open) => {
  if (open) return
  pwdVersion++
  pwd.value = null
  pwdTarget.value = null
  pwdError.value = ''
  pwdLoading.value = false
}, { flush: 'sync' })

async function loadFormProxies() {
  if (formProxyLoading.value) return
  formProxyLoading.value = true
  formProxyError.value = ''
  try {
    const data = await apiGet<{ items: AdminProxy[] }>('/admin/proxies', { page: 1, size: 200 })
    formProxies.value = data.items
  } catch (err) {
    formProxyError.value = err instanceof ApiError ? err.message : '读取代理失败，默认直连。'
    formProxies.value = []
  } finally {
    formProxyLoading.value = false
  }
}

function formProxyChoices(selected: string) {
  return formProxies.value.filter((proxy) => proxy.status === 'active' || String(proxy.id) === selected)
}

function openManual() {
  manual.value = { email: '', password: '', note: '', country: 'CA', try_login: true, proxy_id: '' }
  manualError.value = ''
  showManual.value = true
  void loadFormProxies()
}

function openRegister() {
  reg.value = { count: 1, password: '', invite: '', country: 'CA', proxy_id: '' }
  registerError.value = ''
  showRegister.value = true
  void loadFormProxies()
}

watch(showManual, (open) => { if (!open) manual.value.password = '' }, { flush: 'sync' })
watch(showRegister, (open) => { if (!open) reg.value.password = '' }, { flush: 'sync' })

async function doManual() {
  if (adding.value) return
  if (!manual.value.email.trim() || !manual.value.password) {
    manualError.value = '请填写邮箱和密码。'
    return
  }
  adding.value = true
  manualError.value = ''
  const tryLogin = manual.value.try_login
  try {
    const data = await apiPost<ManualAccountResult>('/admin/accounts', {
      email: manual.value.email.trim(), password: manual.value.password,
      note: manual.value.note.trim() || undefined, country: manual.value.country.trim() || undefined,
      try_login: tryLogin,
      proxy_id: manual.value.proxy_id ? Number(manual.value.proxy_id) : undefined,
    })
    showManual.value = false
    if (data.login?.ok) message.success(data.login.message || '已添加并登录')
    else if (tryLogin) message.warning(data.login?.message || '已添加，但登录失败')
    else message.success('已添加账号，未尝试登录')
    await load()
  } catch (err) {
    manualError.value = err instanceof ApiError ? err.message : '添加账号失败'
  } finally {
    adding.value = false
  }
}

async function doRegister() {
  if (registering.value) return
  registering.value = true
  registerError.value = ''
  try {
    await apiPost<{ task_id: string; account_ids: number[] }>('/admin/accounts/register', {
      count: reg.value.count, password: reg.value.password.trim() || null,
      invite: reg.value.invite.trim() || undefined, country: reg.value.country.trim() || undefined,
      proxy_id: reg.value.proxy_id ? Number(reg.value.proxy_id) : undefined,
    })
    showRegister.value = false
    message.success('注册任务已提交，可在账号清单查看进度')
    await load()
  } catch (err) {
    registerError.value = err instanceof ApiError ? err.message : '提交注册任务失败'
  } finally {
    registering.value = false
  }
}

type AccountActionResult = { text: string; tone?: 'ok' | 'warn' | 'bad' }

function announceAccountAction(id: number, text: string, tone: NonNullable<AccountActionResult['tone']>) {
  if (showDetail.value && detailId.value === id) {
    detailActionResult.value = text
    detailActionTone.value = tone
  } else if (tone === 'bad') message.error(text)
  else if (tone === 'warn') message.warning(text)
  else message.success(text)
}

async function runAccountAction(action: string, a: Account, run: () => Promise<AccountActionResult>, fallback: string) {
  if (busy.value || saving.value || proxySaving.value) return
  busy.value = `${action}:${a.id}`
  detailActionResult.value = ''
  try {
    const result = await run()
    announceAccountAction(a.id, result.text, result.tone ?? 'ok')
    await Promise.all([load(), refreshDetail(a.id)])
  } catch (err) {
    announceAccountAction(a.id, err instanceof ApiError ? err.message : fallback, 'bad')
  } finally {
    busy.value = null
  }
}

function sync(a: Account) {
  return runAccountAction('sync', a, async () => {
    const result = await apiPost<SyncResult>(`/admin/accounts/${a.id}/sync-numbers`)
    return { text: `同步完成：新增 ${result.imported} / 更新 ${result.updated} / 共 ${result.total}` }
  }, '同步号码失败')
}

function relogin(a: Account) {
  return runAccountAction('relogin', a, async () => {
    await apiPost(`/admin/accounts/${a.id}/relogin`)
    return { text: '账号已重新登录' }
  }, '重新登录失败')
}

function verify(a: Account) {
  return runAccountAction('verify', a, async () => {
    const data = await apiPost<{ valid: boolean; message?: string }>(`/admin/accounts/${a.id}/verify`)
    return data.valid ? { text: 'Token 有效' } : { text: data.message || 'Token 已失效', tone: 'warn' }
  }, '验证 Token 失败')
}

function confirmRemove(a: Account) {
  if (busy.value || saving.value) return
  removeTarget.value = a
  showRemove.value = true
}

async function remove() {
  const a = removeTarget.value
  if (!a || busy.value || saving.value) return
  showRemove.value = false
  busy.value = `delete:${a.id}`
  try {
    await apiDelete(`/admin/accounts/${a.id}`)
    message.success('账号已删除')
    if (detailId.value === a.id) showDetail.value = false
    await load()
  } catch (err) {
    const text = err instanceof ApiError ? err.status === 409 ? '该账号仍有生效号码，无法删除。' : err.message : '删除账号失败'
    announceAccountAction(a.id, text, 'bad')
  } finally {
    busy.value = null
  }
}

onMounted(() => {
  void load()
  // 只有标签页可见时才轮询；切回来时立刻补一次静默刷新，不必再等 8 秒。
  poller = createVisibilityPoller({
    intervalMs: 8000,
    tick: () => load(true),
    onResume: () => load(true),
  })
  poller.start()
})
onUnmounted(() => {
  alive = false
  listVersion++
  poller?.stop()
  poller = undefined
})
</script>

<style scoped>
.account-registry { min-width: 0; container-type: inline-size; }
.account-sheet {
  --account-pad: clamp(14px, 2vw, 24px);
  --account-columns: minmax(0, 1.75fr) minmax(0, 1.2fr) minmax(0, 1.28fr);
  background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-lg, 12px); min-width: 0;
}
.account-head, .account-filters { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 4px 16px; border-bottom: 1px solid var(--line); padding-inline: var(--account-pad); }
.account-head { padding-block: 11px; }
.account-head h2 { margin-top: 3px; }
.account-filters { padding-top: 6px; }
.search-form { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: 6px; flex: 0 1 300px; min-width: 0; }
.account-actions, .account-tags, .activity-fields { display: flex; flex-wrap: wrap; align-items: center; gap: 3px 7px; min-width: 0; }
.result-count { padding: 8px var(--account-pad); overflow-wrap: anywhere; }
.result-count, .account-tags, .activity-fields, .account-note, .registration, .row-error, .form-hint, .detail-stats dt { font-size: var(--fs-12, 12px); }
.account-columns, .account-row { display: grid; grid-template-columns: var(--account-columns); gap: 5px 12px; padding-inline: var(--account-pad); min-width: 0; }
.account-columns { padding-block: 8px; background: var(--bg); border-block: 1px solid var(--line); }
.account-row { align-items: start; padding-block: 8px; overflow-wrap: anywhere; }
.account-row + .account-row { border-top: 1px solid var(--line); }
.account-link { text-align: start; color: var(--acc); border: 0; padding: 0; background: none; max-width: 100%; min-height: 29px; font-size: var(--fs-14, 14px); font-weight: 700; cursor: pointer; overflow-wrap: anywhere; }
.account-link:hover, .related-link { text-decoration: underline; text-underline-offset: 3px; }
.account-note, .registration, .row-error { margin-top: 5px; }
.activity-fields strong { color: var(--ink-2); font-weight: 600; }
.registration { display: flex; flex-wrap: wrap; gap: 0 8px; }
.row-error { display: flex; align-items: flex-start; gap: 6px; color: var(--bad); }
.row-error svg { flex: none; margin-top: 2px; }
.list-actions { justify-content: flex-start; }
.detail, .detail-summary, .detail-section, .account-form { display: grid; gap: 12px; min-width: 0; overflow-wrap: anywhere; }
.detail-section { border-top: 1px solid var(--line); padding-top: 12px; }
.detail-section h4 { font-size: var(--fs-14, 14px); }
.detail-section h4 span { margin-left: 5px; }
.detail-stats { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); border-block: 1px solid var(--line); margin: 0; }
.detail-stats > div { padding: 8px 5px; }
.detail-stats > div + div { border-inline-start: 1px solid var(--line); padding-inline-start: 9px; }
.detail-stats dt { color: var(--ink-3); }
.detail-stats dd, .password-values dd { margin: 0; }
.related-list li, .form-switch { display: flex; flex-wrap: wrap; align-items: center; gap: 5px 9px; padding-block: 7px; border-top: 1px solid var(--line); }
.related-link { color: var(--acc); }
.field-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 9px 12px; }
.manual-grid { grid-template-columns: minmax(0, 1.5fr) minmax(0, 1fr); }
.form-field { display: grid; gap: 4px; min-width: 0; }
.form-field > :is(span, label) { color: var(--ink-2); font-weight: 600; font-size: var(--fs-13, 13px); }
.proxy-select {
  width: 100%; min-width: 0; min-height: 44px; padding: 0 11px;
  border: 1px solid var(--control-line); border-radius: var(--r-sm);
  background: var(--surface); color: var(--ink-1); font-size: var(--fs-13, 13px);
}
.form-actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; padding-top: 10px; border-top: 1px solid var(--line); }
.form-switch { align-items: flex-start; }
.form-switch > div { flex: 1 1 14ch; }
.password-values { margin: 0; overflow-wrap: anywhere; }
.password-values > div { padding-block: 8px; border-top: 1px solid var(--line); }
.password-values dt { color: var(--ink-3); }
.value-row { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; }
.value-row :is(strong, span) { min-width: 0; }
.reveal-button { align-self: flex-start; }

@container (max-width: 820px) {
  .account-sheet { --account-columns: minmax(0, 1.45fr) minmax(0, 1fr); }
  .account-columns > :last-child { display: none; }
  .list-actions { grid-column: 1 / -1; }
}
@container (max-width: 560px) {
  .account-columns { display: none; }
  .account-sheet { --account-columns: minmax(0, 1fr); }
  .account-list { border-top: 1px solid var(--line); }
  .list-actions { border-top: 1px solid var(--line); padding-top: 7px; }
  .search-form { flex: 1 0 100%; }
}
@media (pointer: coarse) { .account-actions .btn, .form-actions .btn { min-height: 44px; } }
</style>

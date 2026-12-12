<template>
  <div class="accounts">
    <div class="toolbar">
      <div class="toolbar-left">
        <AppInput
          v-model="q"
          icon="search"
          size="sm"
          placeholder="搜索邮箱 / 备注"
          aria-label="搜索账号"
          class="search"
          @enter="load()"
        />
        <div class="pills" role="group" aria-label="按状态筛选">
          <button
            v-for="f in ACCOUNT_STATUS_FILTERS"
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
      </div>
      <div class="toolbar-right">
        <span class="total faint">
          共 <strong class="mono">{{ total }}</strong> 个
        </span>
        <AppButton size="sm" variant="ghost" :loading="loading" @click="load()">
          <template #icon><Icon name="refresh" :size="14" /></template>
          刷新
        </AppButton>
        <AppButton size="sm" variant="outline" @click="openManual">
          <template #icon><Icon name="userPlus" :size="14" /></template>
          + 手动添加
        </AppButton>
        <AppButton size="sm" variant="primary" @click="openRegister">
          <template #icon><Icon name="sparkles" :size="14" /></template>
          一键注册
        </AppButton>
      </div>
    </div>

    <div v-if="error" class="notice bad" role="alert">
      <Icon name="alert" :size="15" />
      <span>{{ error }}</span>
      <button type="button" class="btn btn-sm btn-outline" @click="load()">重试</button>
    </div>

    <div v-if="loading && accounts.length === 0" class="list" aria-busy="true">
      <div v-for="i in 4" :key="i" class="acc sk-row">
        <div class="sk" style="height: 14px; width: 160px" />
        <div class="sk" style="height: 10px; width: 240px; margin-top: 10px" />
        <div class="sk" style="height: 6px; width: 100%; margin-top: 14px" />
      </div>
    </div>

    <EmptyState
      v-else-if="accounts.length === 0"
      icon="users"
      title="账号池还是空的"
      hint="用「一键注册」让系统自动建邮箱、收验证码并完成注册；也可以手动填入已有邮箱与密码。"
    >
      <template #action>
        <div class="empty-actions">
          <AppButton variant="primary" size="sm" @click="openRegister">
            <template #icon><Icon name="sparkles" :size="14" /></template>
            一键注册
          </AppButton>
          <AppButton variant="outline" size="sm" @click="openManual">
            <template #icon><Icon name="userPlus" :size="14" /></template>
            手动添加
          </AppButton>
        </div>
      </template>
    </EmptyState>

    <div v-else class="list">
      <article v-for="a in accounts" :key="a.id" class="acc fade-up">
        <div class="acc-main">
          <span class="acc-id mono">#{{ a.id }}</span>
          <div class="acc-body">
            <div class="acc-top">
              <span class="email mono" :title="a.email">{{ a.email }}</span>
              <StatusTag :status="a.status" />
              <span v-if="a.has_password" class="mini">密码</span>
              <span v-if="a.has_token" class="mini ok">token</span>
            </div>
            <div class="acc-meta">
              <span>余额 <strong class="mono">{{ a.balance ?? '—' }}</strong></span>
              <span class="sep" aria-hidden="true">·</span>
              <span>登录 {{ shortTime(a.last_login_at) }}</span>
              <span class="sep" aria-hidden="true">·</span>
              <span>保活 {{ shortTime(a.next_keepalive_at) }}</span>
            </div>
            <p v-if="a.note" class="note">{{ a.note }}</p>
          </div>
        </div>

        <div class="acc-progress">
          <ProgressSteps :state="a.register_state" />
          <p v-if="a.last_error" class="err" :title="a.last_error">{{ a.last_error }}</p>
        </div>

        <div class="acc-actions">
          <AppButton
            size="sm"
            variant="ghost"
            icon-only
            aria-label="查看密码"
            title="查看密码"
            @click="openPassword(a)"
          >
            <Icon name="eye" :size="15" />
          </AppButton>
          <AppButton
            size="sm"
            variant="ghost"
            icon-only
            aria-label="重新登录"
            title="重新登录"
            :loading="busy === `relogin:${a.id}`"
            @click="relogin(a)"
          >
            <Icon name="refresh" :size="15" />
          </AppButton>
          <AppButton
            size="sm"
            variant="ghost"
            icon-only
            aria-label="验证 token"
            title="验证 token"
            :loading="busy === `verify:${a.id}`"
            @click="verify(a)"
          >
            <Icon name="shield" :size="15" />
          </AppButton>
          <AppButton
            size="sm"
            variant="ghost"
            icon-only
            aria-label="删除账号"
            title="删除账号"
            :loading="busy === `delete:${a.id}`"
            @click="remove(a)"
          >
            <Icon name="trash" :size="15" />
          </AppButton>
        </div>
      </article>
    </div>

    <!-- 查看密码 -->
    <n-modal v-model:show="showPwd" :mask-closable="true">
      <div class="modal" role="dialog" aria-label="账号密码">
        <header class="modal-head">
          <div>
            <h3>账号密码</h3>
            <p>{{ pwdTarget?.email ?? '' }}</p>
          </div>
          <button
            type="button"
            class="btn btn-ghost btn-sm btn-icon"
            aria-label="关闭"
            @click="showPwd = false"
          >
            <Icon name="x" :size="15" />
          </button>
        </header>
        <div class="modal-body">
          <div v-if="pwdLoading" class="pwd-loading" aria-busy="true">
            <div class="sk" style="height: 44px" />
            <div class="sk" style="height: 44px" />
          </div>
          <div v-else-if="pwdError" class="notice bad" role="alert">
            <Icon name="alert" :size="15" />
            <span>{{ pwdError }}</span>
          </div>
          <template v-else-if="pwd">
            <div class="field">
              <span class="field-label">邮箱</span>
              <div class="copy-row">
                <span class="mono val">{{ pwd.email }}</span>
                <CopyButton :text="pwd.email" label="复制" />
              </div>
            </div>
            <div class="field">
              <span class="field-label">密码（明文）</span>
              <div class="copy-row">
                <span class="mono val pw">{{ pwd.password }}</span>
                <CopyButton :text="pwd.password" label="复制" />
              </div>
              <span class="field-hint">仅用于本地核对，请勿在公共环境展示。</span>
            </div>
          </template>
        </div>
        <footer class="modal-foot">
          <AppButton v-if="pwdError" variant="outline" @click="retryPwd">重试</AppButton>
          <AppButton variant="ghost" @click="showPwd = false">关闭</AppButton>
        </footer>
      </div>
    </n-modal>

    <!-- 手动添加 -->
    <n-modal v-model:show="showManual" :mask-closable="true">
      <div class="modal" role="dialog" aria-label="手动添加账号">
        <header class="modal-head">
          <div>
            <h3>手动添加账号</h3>
            <p>填入已存在的邮箱与密码，不走自动注册流程。</p>
          </div>
          <button
            type="button"
            class="btn btn-ghost btn-sm btn-icon"
            aria-label="关闭"
            @click="showManual = false"
          >
            <Icon name="x" :size="15" />
          </button>
        </header>
        <form class="modal-body" @submit.prevent="doManual">
          <div class="field">
            <span class="field-label">邮箱</span>
            <AppInput
              v-model="manual.email"
              type="email"
              mono
              placeholder="someone@example.com"
              aria-label="账号邮箱"
            />
          </div>
          <div class="field">
            <span class="field-label">密码</span>
            <AppInput
              v-model="manual.password"
              type="password"
              placeholder="账号密码"
              aria-label="账号密码"
            />
          </div>
          <div class="field-row">
            <div class="field">
              <span class="field-label">备注</span>
              <AppInput v-model="manual.note" placeholder="可选，例如来源" aria-label="备注" />
            </div>
            <div class="field narrow">
              <span class="field-label">国家</span>
              <AppInput v-model="manual.country" mono placeholder="CA" aria-label="国家代码" />
            </div>
          </div>
          <label class="switch-row">
            <AppSwitch v-model="manual.try_login" size="sm" ariaLabel="添加后尝试登录" />
            <span>
              <strong>添加后立即尝试登录</strong>
              <span class="faint">后端会验证账号并返回登录结果</span>
            </span>
          </label>
        </form>
        <footer class="modal-foot">
          <AppButton variant="ghost" @click="showManual = false">取消</AppButton>
          <AppButton variant="primary" :loading="adding" @click="doManual">添加账号</AppButton>
        </footer>
      </div>
    </n-modal>

    <!-- 一键注册 -->
    <n-modal v-model:show="showRegister" :mask-closable="true">
      <div class="modal" role="dialog" aria-label="一键注册账号">
        <header class="modal-head">
          <div>
            <h3>一键注册账号</h3>
            <p>串行执行，每个大约 20–60 秒。</p>
          </div>
          <button
            type="button"
            class="btn btn-ghost btn-sm btn-icon"
            aria-label="关闭"
            @click="showRegister = false"
          >
            <Icon name="x" :size="15" />
          </button>
        </header>
        <form class="modal-body" @submit.prevent="doRegister">
          <div class="field-row">
            <div class="field narrow">
              <span class="field-label">数量</span>
              <AppNumber
                v-model="reg.count"
                :min="1"
                :max="5"
                aria-label="注册数量"
              />
              <span class="field-hint">1–5 个</span>
            </div>
            <div class="field narrow">
              <span class="field-label">国家</span>
              <AppInput v-model="reg.country" mono placeholder="CA" aria-label="国家代码" />
            </div>
          </div>
          <div class="field">
            <span class="field-label">密码</span>
            <AppInput
              v-model="reg.password"
              type="password"
              placeholder="8–15 位，留空自动生成"
              aria-label="注册密码"
            />
          </div>
          <div class="field">
            <span class="field-label">邀请码</span>
            <AppInput v-model="reg.invite" placeholder="可选" aria-label="邀请码" />
          </div>
          <div class="notice info">
            <Icon name="info" :size="15" />
            <span>
              流程：temp-mail 建箱 → 发邮箱码 → 自动取码 → 图形验证码识别 → 提交注册 → 自动登录。进度会显示在列表的进度条里。
            </span>
          </div>
        </form>
        <footer class="modal-foot">
          <AppButton variant="ghost" @click="showRegister = false">取消</AppButton>
          <AppButton variant="primary" :loading="registering" @click="doRegister">
            开始注册
          </AppButton>
        </footer>
      </div>
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { NModal, useDialog, useMessage } from 'naive-ui'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import AppNumber from '@/components/AppNumber.vue'
import AppSwitch from '@/components/AppSwitch.vue'
import CopyButton from '@/components/CopyButton.vue'
import EmptyState from '@/components/EmptyState.vue'
import Icon from '@/components/Icon.vue'
import ProgressSteps from '@/components/ProgressSteps.vue'
import StatusTag from '@/components/StatusTag.vue'
import { apiDelete, apiGet, apiPost, ApiError } from '@/api/client'
import type { Account, AccountPassword, ManualAccountResult, Paged } from '@/api/types'
import { ACCOUNT_STATUS_FILTERS } from '@/utils/labels'
import { shortTime } from '@/utils/time'

const message = useMessage()
const dialog = useDialog()

const accounts = ref<Account[]>([])
const total = ref(0)
const loading = ref(false)
const error = ref('')
const status = ref('')
const q = ref('')
const busy = ref<string | null>(null)

const showPwd = ref(false)
const pwdLoading = ref(false)
const pwdError = ref('')
const pwd = ref<AccountPassword | null>(null)
const pwdTarget = ref<Account | null>(null)

const showManual = ref(false)
const adding = ref(false)
const manual = ref({ email: '', password: '', note: '', country: 'CA', try_login: true })

const showRegister = ref(false)
const registering = ref(false)
const reg = ref({ count: 1, password: '', invite: '', country: 'CA' })

let timer: number | undefined

async function load(silent = false) {
  if (loading.value && !silent) return
  if (!silent) loading.value = true
  error.value = ''
  try {
    const data = await apiGet<Paged<Account>>('/admin/accounts', {
      page: 1,
      size: 100,
      status: status.value || undefined,
      q: q.value.trim() || undefined,
    })
    accounts.value = data.items
    total.value = data.total
  } catch (err) {
    if (!silent) error.value = err instanceof ApiError ? err.message : '加载账号失败'
  } finally {
    if (!silent) loading.value = false
  }
}

function setStatus(v: string) {
  status.value = v
  void load()
}

function openManual() {
  manual.value = { email: '', password: '', note: '', country: 'CA', try_login: true }
  showManual.value = true
}

function openRegister() {
  reg.value = { count: 1, password: '', invite: '', country: 'CA' }
  showRegister.value = true
}

function openPassword(a: Account) {
  pwdTarget.value = a
  pwd.value = null
  pwdError.value = ''
  pwdLoading.value = true
  showPwd.value = true
  void fetchPassword(a.id)
}

async function fetchPassword(id: number) {
  pwdLoading.value = true
  pwdError.value = ''
  try {
    pwd.value = await apiGet<AccountPassword>(`/admin/accounts/${id}/password`)
  } catch (err) {
    pwdError.value = err instanceof ApiError ? err.message : '获取密码失败'
    message.error(pwdError.value)
  } finally {
    pwdLoading.value = false
  }
}

function retryPwd() {
  if (pwdTarget.value) void fetchPassword(pwdTarget.value.id)
}

async function doManual() {
  if (adding.value) return
  if (!manual.value.email.trim() || !manual.value.password) {
    message.warning('请填写邮箱和密码')
    return
  }
  adding.value = true
  try {
    const data = await apiPost<ManualAccountResult>('/admin/accounts', {
      email: manual.value.email.trim(),
      password: manual.value.password,
      note: manual.value.note.trim() || undefined,
      country: manual.value.country.trim() || undefined,
      try_login: manual.value.try_login,
    })
    const login = data.login
    if (login && login.ok) message.success(login.message || '添加成功，已登录')
    else message.warning((login && login.message) || '已添加，但登录失败')
    showManual.value = false
    await load()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '添加失败')
  } finally {
    adding.value = false
  }
}

async function doRegister() {
  if (registering.value) return
  registering.value = true
  try {
    await apiPost<{ task_id: string; account_ids: number[] }>('/admin/accounts/register', {
      count: reg.value.count,
      password: reg.value.password.trim() || null,
      invite: reg.value.invite.trim() || undefined,
      country: reg.value.country.trim() || undefined,
    })
    showRegister.value = false
    message.success('已开始注册，进度会在列表里实时更新')
    await load()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '注册失败')
  } finally {
    registering.value = false
  }
}

async function relogin(a: Account) {
  const key = `relogin:${a.id}`
  if (busy.value) return
  busy.value = key
  try {
    await apiPost(`/admin/accounts/${a.id}/relogin`)
    message.success('已重新登录')
    await load()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '登录失败')
  } finally {
    busy.value = null
  }
}

async function verify(a: Account) {
  if (busy.value) return
  busy.value = `verify:${a.id}`
  try {
    const data = await apiPost<{ valid: boolean; message?: string }>(
      `/admin/accounts/${a.id}/verify`,
    )
    if (data.valid) message.success('token 有效')
    else message.warning(data.message || 'token 已失效')
    await load()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '验证失败')
  } finally {
    busy.value = null
  }
}

function remove(a: Account) {
  dialog.warning({
    title: '删除账号',
    content: `确认删除账号 ${a.email}？该操作不可撤销。`,
    positiveText: '删除',
    negativeText: '取消',
    onPositiveClick: () => {
      void doRemove(a)
    },
  })
}

async function doRemove(a: Account) {
  busy.value = `delete:${a.id}`
  try {
    await apiDelete(`/admin/accounts/${a.id}`)
    message.success('已删除')
    await load()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '删除失败')
  } finally {
    busy.value = null
  }
}

onMounted(() => {
  void load()
  timer = window.setInterval(() => {
    if (!document.hidden) void load(true)
  }, 8000)
})

onUnmounted(() => {
  if (timer) window.clearInterval(timer)
})
</script>

<style scoped>
.accounts {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.toolbar-left {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  min-width: 0;
}

.toolbar-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.search {
  width: 200px;
}

.total {
  font-size: 11.5px;
  margin-right: 2px;
}

.total strong {
  color: var(--text);
  font-size: 12.5px;
}

.pills {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 3px;
  border-radius: var(--r-full);
  background: var(--panel-2);
  border: 1px solid var(--line);
}

.pill-btn {
  height: 26px;
  padding: 0 11px;
  border: 0;
  border-radius: var(--r-full);
  background: transparent;
  color: var(--text-dim);
  font-family: inherit;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  white-space: nowrap;
  transition: background var(--t), color var(--t);
}

.pill-btn:hover {
  color: var(--text);
}

.pill-btn.active {
  background: var(--brand-soft);
  color: var(--brand);
  font-weight: 600;
  box-shadow: var(--ring-line);
}

/* ---------- list ---------- */

.list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.acc {
  display: grid;
  grid-template-columns: minmax(0, 1.5fr) minmax(0, 1fr) auto;
  align-items: center;
  gap: 18px;
  padding: 14px 16px;
  border-radius: var(--r-md);
  background: var(--panel);
  border: 1px solid var(--line);
  box-shadow: var(--shadow-1);
  transition: border-color var(--t), background var(--t);
}

.acc:hover {
  border-color: var(--line-2);
}

.sk-row {
  display: block;
  padding: 18px;
}

.acc-main {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  min-width: 0;
}

.acc-id {
  flex: none;
  font-size: 11px;
  color: var(--text-faint);
  padding: 3px 7px;
  border-radius: 6px;
  background: var(--panel-2);
  border: 1px solid var(--line);
  margin-top: 1px;
}

.acc-body {
  min-width: 0;
  flex: 1;
}

.acc-top {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.email {
  font-size: 13.5px;
  font-weight: 600;
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mini {
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.04em;
  padding: 2px 6px;
  border-radius: 5px;
  background: var(--panel-2);
  border: 1px solid var(--line);
  color: var(--text-faint);
}

.mini.ok {
  background: var(--ok-soft);
  border-color: rgba(52, 211, 153, 0.28);
  color: var(--ok);
}

.acc-meta {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-wrap: wrap;
  margin-top: 6px;
  font-size: 11.5px;
  color: var(--text-faint);
}

.acc-meta strong {
  color: var(--text-dim);
}

.sep {
  opacity: 0.5;
}

.note {
  margin-top: 6px;
  font-size: 11.5px;
  color: var(--text-faint);
  line-height: 1.5;
  overflow: hidden;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}

.acc-progress {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.err {
  font-size: 11px;
  color: var(--bad);
  line-height: 1.4;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.acc-actions {
  display: flex;
  align-items: center;
  gap: 2px;
  opacity: 0.35;
  transition: opacity var(--t);
}

.acc:hover .acc-actions,
.acc:focus-within .acc-actions {
  opacity: 1;
}

.acc-actions .btn {
  color: var(--text-faint);
}

.acc-actions .btn:hover {
  color: var(--text);
  background: var(--panel-3);
}

/* ---------- modal bits ---------- */

.pwd-loading {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.copy-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border-radius: var(--r-sm);
  background: var(--panel-2);
  border: 1px solid var(--line);
}

.val {
  flex: 1;
  min-width: 0;
  font-size: 13px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pw {
  font-size: 15px;
  font-weight: 700;
  letter-spacing: 0.06em;
  color: var(--brand);
}

.field-row {
  display: flex;
  gap: 12px;
}

.field-row .field {
  flex: 1;
}

.field-row .field.narrow {
  flex: 0 0 96px;
}

.switch-row {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 12px;
  border-radius: var(--r-sm);
  background: var(--panel-2);
  border: 1px solid var(--line);
  cursor: pointer;
}

.switch-row > span {
  display: flex;
  flex-direction: column;
  gap: 1px;
  line-height: 1.45;
}

.switch-row strong {
  font-size: 12.5px;
  font-weight: 600;
}

.switch-row .faint {
  font-size: 11px;
}

.empty-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  justify-content: center;
}

@media (max-width: 900px) {
  .acc {
    grid-template-columns: minmax(0, 1fr) auto;
    row-gap: 12px;
  }

  .acc-progress {
    grid-column: 1 / -1;
    grid-row: 2;
  }

  .acc-actions {
    opacity: 1;
  }
}

@media (max-width: 560px) {
  .search {
    width: 100%;
  }

  .toolbar-left {
    width: 100%;
  }

  .pills {
    overflow-x: auto;
    max-width: 100%;
  }
}
</style>

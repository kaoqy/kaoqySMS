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
        <span class="total faint">共 <strong class="mono">{{ total }}</strong> 个</span>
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
          <button type="button" class="acc-body" :aria-label="`查看账号 ${a.email} 详情`" @click="openDetail(a)">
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
          </button>
        </div>

        <div class="acc-progress">
          <ProgressSteps :state="a.register_state" />
          <p v-if="a.last_error" class="err" :title="a.last_error">{{ a.last_error }}</p>
        </div>

        <div class="acc-actions">
          <AppButton
            size="sm"
            variant="outline"
            class="sync-btn"
            :loading="busy === `sync:${a.id}`"
            :aria-label="`同步 ${a.email} 的号码`"
            title="从上游拉取该账号已购买的号码"
            @click="sync(a)"
          >
            <template #icon><Icon name="sync" :size="14" /></template>
            同步号码
          </AppButton>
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

    <!-- 账号详情抽屉 -->
    <n-drawer v-model:show="showDetail" :width="452" placement="right">
      <div class="drawer" role="dialog" aria-label="账号详情">
        <header class="drawer-head">
          <div class="drawer-titles">
            <span class="caps">账号详情</span>
            <h3 class="mono">{{ detail?.email ?? '加载中…' }}</h3>
            <div class="row wrap" v-if="detail">
              <StatusTag :status="detail.status" />
              <span class="chip mono">#{{ detail.id }}</span>
              <span v-if="detail.kitesim_user_id" class="chip mono">
                uid {{ detail.kitesim_user_id }}
              </span>
            </div>
          </div>
          <button type="button" class="btn btn-ghost btn-sm btn-icon" aria-label="关闭详情" @click="showDetail = false">
            <Icon name="x" :size="15" />
          </button>
        </header>

        <div v-if="detailLoading" class="drawer-body" aria-busy="true">
          <div class="sk" style="height: 44px" />
          <div class="sk" style="height: 44px" />
          <div class="sk" style="height: 120px" />
        </div>

        <div v-else-if="detail" class="drawer-body">
          <div class="kv">
            <div class="kv-item">
              <span class="caps">余额</span>
              <strong class="mono">{{ detail.balance ?? '—' }}</strong>
            </div>
            <div class="kv-item">
              <span class="caps">登录</span>
              <strong class="mono small">{{ shortTime(detail.last_login_at) }}</strong>
            </div>
            <div class="kv-item">
              <span class="caps">保活</span>
              <strong class="mono small">{{ shortTime(detail.next_keepalive_at) }}</strong>
            </div>
          </div>

          <p v-if="detail.last_error" class="notice bad">{{ detail.last_error }}</p>

          <div class="drawer-actions">
            <AppButton
              variant="primary"
              size="sm"
              :loading="busy === `sync:${detail.id}`"
              @click="sync(detail)"
            >
              <template #icon><Icon name="sync" :size="14" /></template>
              同步号码
            </AppButton>
            <AppButton variant="outline" size="sm" :loading="busy === `relogin:${detail.id}`" @click="relogin(detail)">
              <template #icon><Icon name="refresh" :size="14" /></template>
              重新登录
            </AppButton>
            <AppButton variant="outline" size="sm" :loading="busy === `verify:${detail.id}`" @click="verify(detail)">
              <template #icon><Icon name="shield" :size="14" /></template>
              验证 token
            </AppButton>
            <AppButton variant="outline" size="sm" @click="openPassword(detail)">
              <template #icon><Icon name="eye" :size="14" /></template>
              查看密码
            </AppButton>
          </div>

          <section class="drawer-sec">
            <div class="between">
              <h4>已购号码</h4>
              <span class="faint mono">{{ detail.numbers.length }}</span>
            </div>
            <ul v-if="detail.numbers.length > 0" class="num-list">
              <li v-for="n in detail.numbers" :key="n.id" class="num-row">
                <RouterLink :to="`/admin/numbers/${n.id}`" class="num-link mono">
                  {{ n.phone_display }}
                </RouterLink>
                <StatusTag :status="n.status" />
                <span v-if="n.is_public" class="chip">公开</span>
                <span class="faint num-exp">{{ n.expire_at ? shortTime(n.expire_at) : '—' }}</span>
              </li>
            </ul>
            <p v-else class="faint small">
              本地还没有这个账号的号码。点「同步号码」从上游拉取。
            </p>
          </section>

          <section class="drawer-sec">
            <h4>编辑</h4>
            <div class="field">
              <span class="field-label">状态</span>
              <AppSelect v-model="edit.status" :options="STATUS_OPTIONS" aria-label="账号状态" />
            </div>
            <div class="field">
              <span class="field-label">备注</span>
              <AppInput v-model="edit.note" placeholder="可选" aria-label="账号备注" />
            </div>
            <div class="row">
              <AppButton variant="outline" size="sm" :loading="saving" @click="saveEdit">保存修改</AppButton>
              <AppButton variant="danger" size="sm" @click="remove(detail)">删除账号</AppButton>
            </div>
          </section>
        </div>
      </div>
    </n-drawer>

    <!-- 查看密码 -->
    <n-modal v-model:show="showPwd" :mask-closable="true">
      <div class="modal" role="dialog" aria-label="账号密码">
        <header class="modal-head">
          <div>
            <h3>账号密码</h3>
            <p>{{ pwdTarget?.email ?? '' }}</p>
          </div>
          <button type="button" class="btn btn-ghost btn-sm btn-icon" aria-label="关闭" @click="showPwd = false">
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
          <button type="button" class="btn btn-ghost btn-sm btn-icon" aria-label="关闭" @click="showManual = false">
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
              <span class="faint">登录成功后会自动同步该账号已购买的号码</span>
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
          <button type="button" class="btn btn-ghost btn-sm btn-icon" aria-label="关闭" @click="showRegister = false">
            <Icon name="x" :size="15" />
          </button>
        </header>
        <form class="modal-body" @submit.prevent="doRegister">
          <div class="field-row">
            <div class="field narrow">
              <span class="field-label">数量</span>
              <AppNumber v-model="reg.count" :min="1" :max="5" aria-label="注册数量" />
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
          <AppButton variant="primary" :loading="registering" @click="doRegister">开始注册</AppButton>
        </footer>
      </div>
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { NDrawer, NModal, useDialog, useMessage } from 'naive-ui'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import AppNumber from '@/components/AppNumber.vue'
import AppSelect from '@/components/AppSelect.vue'
import AppSwitch from '@/components/AppSwitch.vue'
import CopyButton from '@/components/CopyButton.vue'
import EmptyState from '@/components/EmptyState.vue'
import Icon from '@/components/Icon.vue'
import ProgressSteps from '@/components/ProgressSteps.vue'
import StatusTag from '@/components/StatusTag.vue'
import { apiDelete, apiGet, apiPatch, apiPost, ApiError } from '@/api/client'
import type {
  Account,
  AccountDetail,
  AccountPassword,
  ManualAccountResult,
  Paged,
  SyncResult,
} from '@/api/types'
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

const showDetail = ref(false)
const detailLoading = ref(false)
const detail = ref<AccountDetail | null>(null)
const edit = ref({ status: 'active', note: '' })
const saving = ref(false)

const STATUS_OPTIONS = [
  { label: 'active（正常）', value: 'active' },
  { label: 'need_relogin（需重登）', value: 'need_relogin' },
  { label: 'banned（封禁）', value: 'banned' },
  { label: 'disabled（停用）', value: 'disabled' },
]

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

/* ---------- 详情抽屉 ---------- */

async function openDetail(a: Account) {
  showDetail.value = true
  detailLoading.value = true
  detail.value = null
  edit.value = { status: a.status, note: a.note ?? '' }
  try {
    const data = await apiGet<AccountDetail>(`/admin/accounts/${a.id}`)
    detail.value = data
    edit.value = { status: data.status, note: data.note ?? '' }
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '加载账号详情失败')
  } finally {
    detailLoading.value = false
  }
}

async function refreshDetail(id: number) {
  if (!showDetail.value) return
  try {
    const data = await apiGet<AccountDetail>(`/admin/accounts/${id}`)
    detail.value = data
  } catch {
    /* 详情刷新失败不打断主流程 */
  }
}

async function saveEdit() {
  const d = detail.value
  if (!d || saving.value) return
  saving.value = true
  try {
    const updated = await apiPatch<Account>(`/admin/accounts/${d.id}`, {
      status: edit.value.status,
      note: edit.value.note.trim(),
    })
    detail.value = { ...d, ...updated }
    message.success('已保存')
    await load(true)
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '保存失败')
  } finally {
    saving.value = false
  }
}

/* ---------- 同步号码 ---------- */

async function sync(a: Account): Promise<SyncResult | null> {
  if (busy.value) return null
  busy.value = `sync:${a.id}`
  try {
    const r = await apiPost<SyncResult>(`/admin/accounts/${a.id}/sync-numbers`)
    message.success(`同步完成：新增 ${r.imported} / 更新 ${r.updated} / 共 ${r.total}`)
    await load(true)
    await refreshDetail(a.id)
    return r
  } catch (err) {
    message.error(err instanceof ApiError ? `同步失败：${err.message}` : '同步失败')
    return null
  } finally {
    busy.value = null
  }
}

/* ---------- 密码 ---------- */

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

/* ---------- 添加 / 注册 ---------- */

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
    if (login && login.ok) {
      message.success(login.message || '添加成功，已登录')
      showManual.value = false
      // 登录成功 → 自动同步该账号已有的号码（修「看不到已购号码」）
      busy.value = `sync:${data.account.id}`
      try {
        const r = await apiPost<SyncResult>(`/admin/accounts/${data.account.id}/sync-numbers`)
        message.success(`已同步号码：新增 ${r.imported} / 更新 ${r.updated} / 共 ${r.total}`)
      } catch (err) {
        message.warning(
          err instanceof ApiError ? `账号已添加，但同步失败：${err.message}` : '账号已添加，但同步失败',
        )
      } finally {
        busy.value = null
      }
    } else {
      message.warning((login && login.message) || '已添加，但登录失败')
      showManual.value = false
    }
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

/* ---------- 单个操作 ---------- */

async function relogin(a: Account) {
  const key = `relogin:${a.id}`
  if (busy.value) return
  busy.value = key
  try {
    await apiPost(`/admin/accounts/${a.id}/relogin`)
    message.success('已重新登录')
    await load(true)
    await refreshDetail(a.id)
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
    const data = await apiPost<{ valid: boolean; message?: string }>(`/admin/accounts/${a.id}/verify`)
    if (data.valid) message.success('token 有效')
    else message.warning(data.message || 'token 已失效')
    await load(true)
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
    if (detail.value?.id === a.id) showDetail.value = false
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
  gap: var(--sp-3);
}

.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-3);
  flex-wrap: wrap;
}

.toolbar-left {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  flex-wrap: wrap;
  min-width: 0;
}

.toolbar-right {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  flex-wrap: wrap;
}

.search {
  width: 200px;
}

.total {
  font-size: var(--fs-11);
  margin-right: 2px;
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

/* ---------- list ---------- */

.list {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
}

.acc {
  display: grid;
  grid-template-columns: minmax(0, 1.5fr) minmax(0, 1fr) auto;
  align-items: center;
  gap: var(--sp-4);
  padding: 13px 15px;
  border-radius: var(--r-md);
  background: var(--glass-bg);
  backdrop-filter: blur(var(--blur-md));
  -webkit-backdrop-filter: blur(var(--blur-md));
  border: 1px solid var(--line);
  box-shadow: var(--sh-1);
  transition:
    border-color var(--t),
    background var(--t);
}

.acc:hover {
  border-color: var(--acc-line);
}

.sk-row {
  display: block;
  padding: 18px;
}

.acc-main {
  display: flex;
  align-items: flex-start;
  gap: var(--sp-3);
  min-width: 0;
}

.acc-id {
  flex: none;
  font-size: var(--fs-11);
  color: var(--ink-3);
  padding: 3px 7px;
  border-radius: var(--r-xs);
  background: var(--glass-bg-2);
  border: 1px solid var(--line);
  margin-top: 1px;
}

.acc-body {
  min-width: 0;
  flex: 1;
  display: block;
  text-align: left;
  padding: 0;
  border: 0;
  background: transparent;
  color: inherit;
  font-family: inherit;
  cursor: pointer;
  border-radius: var(--r-xs);
}

.acc-top {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  flex-wrap: wrap;
}

.email {
  font-size: var(--fs-13);
  font-weight: var(--fw-semibold);
  color: var(--ink-1);
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.mini {
  font-size: var(--fs-10);
  font-weight: var(--fw-semibold);
  letter-spacing: var(--ls-wide);
  padding: 2px 6px;
  border-radius: var(--r-xs);
  background: var(--glass-bg-2);
  border: 1px solid var(--line);
  color: var(--ink-3);
}

.mini.ok {
  background: var(--ok-soft);
  border-color: color-mix(in srgb, var(--ok) 28%, transparent);
  color: var(--ok);
}

.acc-meta {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-wrap: wrap;
  margin-top: 5px;
  font-size: var(--fs-11);
  color: var(--ink-3);
}

.acc-meta strong {
  color: var(--ink-2);
}

.sep {
  opacity: 0.5;
}

.note {
  margin-top: 5px;
  font-size: var(--fs-11);
  color: var(--ink-3);
  line-height: var(--lh-snug);
  overflow: hidden;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}

.acc-progress {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.err {
  font-size: var(--fs-10);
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
}

.sync-btn {
  margin-right: 2px;
}

.acc-actions .btn {
  color: var(--ink-3);
}

.acc-actions .btn:hover {
  color: var(--ink-1);
  background: var(--glass-bg-2);
}

.sync-btn {
  color: var(--ink-2);
}

/* ---------- drawer ---------- */

.drawer {
  display: flex;
  flex-direction: column;
  height: 100%;
  background: var(--surface);
}

.drawer-head {
  display: flex;
  align-items: flex-start;
  gap: var(--sp-3);
  padding: var(--sp-5);
  border-bottom: 1px solid var(--line);
}

.drawer-titles {
  min-width: 0;
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.drawer-titles h3 {
  font-size: var(--fs-16);
  font-weight: var(--fw-bold);
  letter-spacing: var(--ls-tight);
  color: var(--ink-1);
  word-break: break-all;
}

.drawer-body {
  padding: var(--sp-5);
  display: flex;
  flex-direction: column;
  gap: var(--sp-4);
  overflow-y: auto;
}

.kv {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--sp-2);
}

.kv-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 10px 12px;
  border-radius: var(--r-sm);
  background: var(--glass-bg-2);
  border: 1px solid var(--line);
}

.kv-item strong {
  font-size: var(--fs-14);
  font-weight: var(--fw-bold);
  color: var(--ink-1);
}

.kv-item strong.small {
  font-size: var(--fs-12);
}

.drawer-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--sp-2);
}

.drawer-sec {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  padding-top: var(--sp-3);
  border-top: 1px solid var(--line);
}

.drawer-sec h4 {
  font-size: var(--fs-12);
  font-weight: var(--fw-bold);
  letter-spacing: var(--ls-wide);
  text-transform: uppercase;
  color: var(--ink-3);
}

.num-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.num-row {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  padding: 8px 10px;
  border-radius: var(--r-sm);
  background: var(--glass-bg-2);
  border: 1px solid var(--line);
}

.num-link {
  font-size: var(--fs-12);
  font-weight: var(--fw-semibold);
  color: var(--acc);
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}

.num-exp {
  font-size: var(--fs-10);
  white-space: nowrap;
}

.small {
  font-size: var(--fs-11);
  line-height: var(--lh-base);
}

/* ---------- modal bits ---------- */

.pwd-loading {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
}

.copy-row {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  padding: 10px 12px;
  border-radius: var(--r-sm);
  background: var(--glass-bg-2);
  border: 1px solid var(--line);
}

.val {
  flex: 1;
  min-width: 0;
  font-size: var(--fs-13);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pw {
  font-size: var(--fs-14);
  font-weight: var(--fw-bold);
  letter-spacing: 0.06em;
  color: var(--acc);
}

.field-row {
  display: flex;
  gap: var(--sp-3);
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
  gap: var(--sp-2);
  padding: 12px;
  border-radius: var(--r-sm);
  background: var(--glass-bg-2);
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
  font-size: var(--fs-12);
  font-weight: var(--fw-semibold);
  color: var(--ink-1);
}

.switch-row .faint {
  font-size: var(--fs-11);
}

.empty-actions {
  display: flex;
  gap: var(--sp-2);
  flex-wrap: wrap;
  justify-content: center;
}

@media (max-width: 900px) {
  .acc {
    grid-template-columns: minmax(0, 1fr);
    row-gap: var(--sp-3);
  }

  .acc-progress {
    grid-row: 2;
  }

  .acc-actions {
    flex-wrap: wrap;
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

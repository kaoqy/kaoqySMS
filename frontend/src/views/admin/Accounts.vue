<template>
  <div>
    <div class="spread toolbar">
      <div class="row">
        <n-select v-model:value="status" :options="statusOptions" size="small"
                  style="width: 140px" @update:value="load" clearable placeholder="全部状态" />
        <n-input v-model:value="q" size="small" placeholder="搜索邮箱/备注" style="width: 200px"
                 @keyup.enter="load" />
      </div>
      <div class="row">
        <n-button size="small" @click="openRegister">＋ 一键注册</n-button>
        <n-button size="small" quaternary @click="load">刷新</n-button>
      </div>
    </div>

    <n-card size="small">
      <n-table :bordered="false" :single-line="false" size="small">
        <thead>
          <tr>
            <th>ID</th><th>邮箱</th><th>状态</th><th>进度</th><th>余额</th>
            <th>最近登录</th><th>下次保活</th><th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="a in accounts" :key="a.id">
            <td class="mono">{{ a.id }}</td>
            <td class="mono email">{{ a.email }}</td>
            <td><status-tag :status="a.status" kind="account" /></td>
            <td class="muted small">{{ a.register_state }}</td>
            <td>{{ a.balance ?? '--' }}</td>
            <td class="muted small">{{ shortTime(a.last_login_at) }}</td>
            <td class="muted small">{{ shortTime(a.next_keepalive_at) }}</td>
            <td>
              <div class="row">
                <n-button size="tiny" @click="relogin(a)">重登</n-button>
                <n-button size="tiny" quaternary @click="verify(a)">验证</n-button>
                <n-button size="tiny" quaternary type="error" @click="remove(a)">删除</n-button>
              </div>
            </td>
          </tr>
          <tr v-if="accounts.length === 0">
            <td colspan="8" class="muted center">还没有账号，点右上角「一键注册」</td>
          </tr>
        </tbody>
      </n-table>
    </n-card>

    <n-modal v-model:show="showRegister" preset="card" title="一键注册账号" style="max-width: 420px">
      <n-form>
        <n-form-item label="数量（1-5，串行执行）">
          <n-input-number v-model:value="form.count" :min="1" :max="5" style="width: 100%" />
        </n-form-item>
        <n-form-item label="密码（留空自动生成）">
          <n-input v-model:value="form.password" placeholder="8-15 位，留空自动" />
        </n-form-item>
        <n-form-item label="邀请码（可空）">
          <n-input v-model:value="form.invite" placeholder="invite" />
        </n-form-item>
        <n-alert type="info" :bordered="false">
          流程：temp-mail 建箱 → 发邮箱码 → 自动取码 → 图形验证码识别 → 提交注册 → 自动登录。
          全程约 20-60 秒/个，进度看列表里的「进度」列。
        </n-alert>
      </n-form>
      <template #footer>
        <div class="row" style="justify-content: flex-end">
          <n-button size="small" @click="showRegister = false">取消</n-button>
          <n-button size="small" type="primary" :loading="registering" @click="doRegister">
            开始注册
          </n-button>
        </div>
      </template>
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import {
  NAlert, NButton, NCard, NForm, NFormItem, NInput, NInputNumber, NModal, NSelect,
  NTable, useMessage,
} from 'naive-ui'
import { apiDelete, apiGet, apiPost, ApiError } from '@/api/client'
import type { Account, Paged } from '@/api/types'
import StatusTag from '@/components/StatusTag.vue'
import { shortTime } from '@/utils/time'

const message = useMessage()
const accounts = ref<Account[]>([])
const status = ref<string | null>(null)
const q = ref('')
const showRegister = ref(false)
const registering = ref(false)
const form = ref({ count: 1, password: '', invite: '' })
let timer: number | undefined

const statusOptions = ['active', 'need_relogin', 'banned', 'disabled'].map((s) => ({
  label: s, value: s,
}))

async function load() {
  try {
    const data = await apiGet<Paged<Account>>('/admin/accounts', {
      page: 1, size: 100, status: status.value ?? undefined, q: q.value || undefined,
    })
    accounts.value = data.items
  } catch {
    message.error('加载账号失败')
  }
}

function openRegister() {
  form.value = { count: 1, password: '', invite: '' }
  showRegister.value = true
}

async function doRegister() {
  registering.value = true
  try {
    await apiPost('/admin/accounts/register', {
      count: form.value.count,
      password: form.value.password || null,
      invite: form.value.invite,
    })
    showRegister.value = false
    message.success('已开始注册，稍后刷新看结果')
    await load()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '注册失败')
  } finally {
    registering.value = false
  }
}

async function relogin(a: Account) {
  try {
    await apiPost(`/admin/accounts/${a.id}/relogin`)
    message.success('已重新登录')
    await load()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '登录失败')
  }
}

async function verify(a: Account) {
  try {
    const data = await apiPost<{ valid: boolean; message?: string }>(
      `/admin/accounts/${a.id}/verify`)
    if (data.valid) message.success('token 有效')
    else message.warning(data.message ?? 'token 失效')
    await load()
  } catch {
    message.error('验证失败')
  }
}

async function remove(a: Account) {
  if (!window.confirm(`确认删除账号 ${a.email}？`)) return
  try {
    await apiDelete(`/admin/accounts/${a.id}`)
    message.success('已删除')
    await load()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '删除失败')
  }
}

onMounted(() => {
  void load()
  timer = window.setInterval(() => { void load() }, 8000)   // 跟进注册进度
})
onUnmounted(() => { if (timer) window.clearInterval(timer) })
</script>

<style scoped>
.toolbar { padding: 4px 0 12px; }
.email { font-size: 12px; max-width: 220px; overflow: hidden; text-overflow: ellipsis; }
.small { font-size: 12px; }
.center { text-align: center; }
</style>

<template>
  <div>
    <n-card size="small" title="Telegram 推送" class="sec">
      <n-form label-placement="left" label-width="160">
        <n-form-item label="启用">
          <n-switch v-model:value="f.tg_enabled" />
        </n-form-item>
        <n-form-item label="Bot Token">
          <n-input v-model:value="f.tg_bot_token" placeholder="123456:ABC..." />
        </n-form-item>
        <n-form-item label="Chat ID">
          <n-input v-model:value="f.tg_chat_id" placeholder="-1001234567890" />
        </n-form-item>
        <n-form-item label="推送短信">
          <n-switch v-model:value="f.tg_on_sms" />
        </n-form-item>
        <n-form-item label="推送支付成功">
          <n-switch v-model:value="f.tg_on_order_paid" />
        </n-form-item>
        <n-form-item label="推送注册成功">
          <n-switch v-model:value="f.tg_on_register" />
        </n-form-item>
        <n-form-item label="推送错误">
          <n-switch v-model:value="f.tg_on_error" />
        </n-form-item>
      </n-form>
      <div class="row">
        <n-button size="small" :loading="testing" @click="testTg">发送测试消息</n-button>
      </div>
    </n-card>

    <n-card size="small" title="temp-mail（自动建邮箱）" class="sec">
      <n-form label-placement="left" label-width="160">
        <n-form-item label="Provider">
          <n-select v-model:value="f.mail_provider" :options="providerOptions" />
        </n-form-item>
        <n-form-item label="接口地址">
          <n-input v-model:value="f.mail_base" />
        </n-form-item>
        <n-form-item label="管理员密码">
          <n-input v-model:value="f.mail_admin_password" type="password"
                   show-password-on="click" placeholder="留空表示不修改" />
        </n-form-item>
        <n-form-item label="邮箱域名">
          <n-input v-model:value="f.mail_domain" />
        </n-form-item>
      </n-form>
      <n-alert type="info" :bordered="false">
        公开建箱接口需要 Turnstile，本平台用 /admin/new_address + 管理员密码建箱。
        若某个版本返回里没有 jwt，请用 <code>scripts/probe_temp_mail.py</code> 确认真实字段，
        必要时切到 static_pool。
      </n-alert>
    </n-card>

    <n-card size="small" title="轮询 / 保活" class="sec">
      <n-form label-placement="left" label-width="160">
        <n-form-item label="短信轮询（秒）">
          <n-input-number v-model:value="f.sms_poll_interval" :min="5" :max="300" />
        </n-form-item>
        <n-form-item label="订单轮询（秒）">
          <n-input-number v-model:value="f.order_poll_interval" :min="10" :max="600" />
        </n-form-item>
        <n-form-item label="前台限流（次/分）">
          <n-input-number v-model:value="f.public_rate_limit" :min="1" :max="60" />
        </n-form-item>
        <n-form-item label="启用每日保活">
          <n-switch v-model:value="f.keepalive_enabled" />
        </n-form-item>
        <n-form-item label="保活窗口">
          <div class="row">
            <n-input v-model:value="f.keepalive_window_start" style="width: 90px" />
            <span class="muted">→</span>
            <n-input v-model:value="f.keepalive_window_end" style="width: 90px" />
          </div>
        </n-form-item>
      </n-form>
    </n-card>

    <n-card size="small" title="上游参数（Kitesim）" class="sec">
      <n-form label-placement="left" label-width="160">
        <n-form-item label="$1 试用套餐 ID">
          <n-input v-model:value="f.kitesim_trial_package_id"
                   placeholder="1958014808238002177" />
        </n-form-item>
        <n-form-item label="备用套餐 ID">
          <n-input v-model:value="f.kitesim_fallback_package_id"
                   placeholder="1958014854161436673" />
        </n-form-item>
        <n-form-item label="默认支付方式">
          <n-select v-model:value="f.kitesim_pay_method_id" :options="payMethodOptions" />
        </n-form-item>
        <n-form-item label="最小请求间隔(ms)">
          <n-input-number v-model:value="f.kitesim_min_interval_ms" :min="0" :max="5000" />
        </n-form-item>
        <n-form-item label="最大并发">
          <n-input-number v-model:value="f.kitesim_max_concurrency" :min="1" :max="8" />
        </n-form-item>
      </n-form>
    </n-card>

    <n-card size="small" title="修改管理员密码" class="sec">
      <n-form label-placement="left" label-width="160">
        <n-form-item label="原密码">
          <n-input v-model:value="pwd.old" type="password" show-password-on="click" />
        </n-form-item>
        <n-form-item label="新密码">
          <n-input v-model:value="pwd.next" type="password" show-password-on="click" />
        </n-form-item>
      </n-form>
      <n-button size="small" @click="changePassword">修改密码</n-button>
    </n-card>

    <div class="save">
      <n-button type="primary" :loading="saving" @click="save">保存设置</n-button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import {
  NAlert, NButton, NCard, NForm, NFormItem, NInput, NInputNumber, NSelect, NSwitch,
  useMessage,
} from 'naive-ui'
import { apiGet, apiPost, apiPut, ApiError } from '@/api/client'

interface Settings {
  tg_enabled: boolean
  tg_bot_token: string
  tg_chat_id: string
  tg_on_sms: boolean
  tg_on_order_paid: boolean
  tg_on_register: boolean
  tg_on_error: boolean
  mail_provider: string
  mail_base: string
  mail_admin_password: string
  mail_domain: string
  sms_poll_interval: number
  order_poll_interval: number
  public_rate_limit: number
  keepalive_enabled: boolean
  keepalive_window_start: string
  keepalive_window_end: string
  kitesim_trial_package_id: string
  kitesim_fallback_package_id: string
  kitesim_pay_method_id: number
  kitesim_min_interval_ms: number
  kitesim_max_concurrency: number
}

function emptySettings(): Settings {
  return {
    tg_enabled: false, tg_bot_token: '', tg_chat_id: '',
    tg_on_sms: true, tg_on_order_paid: true, tg_on_register: true, tg_on_error: true,
    mail_provider: 'cf_admin_api', mail_base: '', mail_admin_password: '', mail_domain: '',
    sms_poll_interval: 5, order_poll_interval: 10, public_rate_limit: 6,
    keepalive_enabled: true, keepalive_window_start: '02:00', keepalive_window_end: '06:00',
    kitesim_trial_package_id: '1958014808238002177',
    kitesim_fallback_package_id: '1958014854161436673',
    kitesim_pay_method_id: 2, kitesim_min_interval_ms: 300, kitesim_max_concurrency: 2,
  }
}

const message = useMessage()
const saving = ref(false)
const testing = ref(false)
const f = ref<Settings>(emptySettings())
const pwd = ref({ old: '', next: '' })

const payMethodOptions = [
  { label: '2 · 支付宝（allinpay）', value: 2 },
  { label: '9 · 香港支付宝（mbpay）', value: 9 },
  { label: '22 · OnlyPay 收银台', value: 22 },
]

const providerOptions = [
  { label: 'cf_admin_api（推荐）', value: 'cf_admin_api' },
  { label: 'static_pool（预置邮箱池）', value: 'static_pool' },
]

const EDITABLE = [
  'tg_enabled', 'tg_bot_token', 'tg_chat_id', 'tg_on_sms', 'tg_on_order_paid',
  'tg_on_register', 'tg_on_error', 'mail_provider', 'mail_base', 'mail_admin_password',
  'mail_domain', 'sms_poll_interval', 'order_poll_interval', 'public_rate_limit',
  'keepalive_enabled', 'keepalive_window_start', 'keepalive_window_end',
  'kitesim_trial_package_id', 'kitesim_fallback_package_id', 'kitesim_pay_method_id',
  'kitesim_min_interval_ms', 'kitesim_max_concurrency',
]

async function load() {
  try {
    const data = await apiGet<Record<string, unknown>>('/admin/settings')
    const next = emptySettings() as unknown as Record<string, unknown>
    for (const key of EDITABLE) {
      if (data[key] !== undefined && data[key] !== null) next[key] = data[key]
    }
    next.mail_admin_password = ''
    f.value = next as unknown as Settings
  } catch {
    message.error('加载设置失败')
  }
}

async function save() {
  saving.value = true
  try {
    const values: Record<string, unknown> = {}
    const src = f.value as unknown as Record<string, unknown>
    for (const key of EDITABLE) {
      const v = src[key]
      if (key === 'mail_admin_password' && (!v || String(v).includes('*'))) continue
      values[key] = v
    }
    await apiPut('/admin/settings', { values })
    message.success('已保存')
    await load()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '保存失败')
  } finally {
    saving.value = false
  }
}

async function testTg() {
  testing.value = true
  try {
    await apiPost('/admin/settings/tg/test')
    message.success('已发送，请查看 Telegram')
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '发送失败')
  } finally {
    testing.value = false
  }
}

async function changePassword() {
  if (!pwd.value.old || !pwd.value.next) {
    message.warning('请填写原密码和新密码')
    return
  }
  try {
    await apiPost('/admin/password', { old_password: pwd.value.old,
      new_password: pwd.value.next })
    message.success('已修改')
    pwd.value = { old: '', next: '' }
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '修改失败')
  }
}

onMounted(load)
</script>

<style scoped>
.sec { margin-bottom: 12px; }
.save { position: sticky; bottom: 12px; display: flex; justify-content: flex-end; }
</style>

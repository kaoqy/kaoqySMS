<template>
  <div class="settings">
    <div v-if="loading" class="stack" aria-busy="true">
      <div v-for="i in 3" :key="i" class="card" style="padding: 18px">
        <div class="sk" style="height: 14px; width: 140px" />
        <div class="sk" style="height: 38px; margin-top: 16px" />
        <div class="sk" style="height: 38px; margin-top: 10px" />
      </div>
    </div>

    <template v-else>
      <SettingsSection icon="send" title="Telegram 推送" desc="短信、支付、注册与错误通知">
        <template #actions>
          <AppButton size="sm" variant="outline" :loading="testing" @click="testTg">
            <template #icon><Icon name="send" :size="13" /></template>
            发送测试
          </AppButton>
        </template>

        <div class="row-field">
          <span class="lbl">启用推送</span>
          <AppSwitch v-model="f.tg_enabled" ariaLabel="启用 Telegram 推送" />
        </div>
        <div class="row-field">
          <span class="lbl">Bot Token</span>
          <AppInput
            v-model="f.tg_bot_token"
            mono
            :placeholder="secretsSet.tg_bot_token ? '已设置，留空表示不修改' : '123456:ABC...'"
            aria-label="Telegram Bot Token"
          />
        </div>
        <div class="row-field">
          <span class="lbl">Chat ID</span>
          <AppInput
            v-model="f.tg_chat_id"
            mono
            placeholder="-1001234567890"
            aria-label="Telegram Chat ID"
          />
        </div>
        <div class="switch-grid">
          <label class="switch-item">
            <AppSwitch v-model="f.tg_on_sms" size="sm" ariaLabel="推送短信" />
            <span>推送短信</span>
          </label>
          <label class="switch-item">
            <AppSwitch v-model="f.tg_on_order_paid" size="sm" ariaLabel="推送支付成功" />
            <span>推送支付成功</span>
          </label>
          <label class="switch-item">
            <AppSwitch v-model="f.tg_on_register" size="sm" ariaLabel="推送注册成功" />
            <span>推送注册成功</span>
          </label>
          <label class="switch-item">
            <AppSwitch v-model="f.tg_on_error" size="sm" ariaLabel="推送错误" />
            <span>推送错误</span>
          </label>
        </div>
      </SettingsSection>

      <SettingsSection icon="mail" title="temp-mail" desc="一键注册时自动建邮箱、收验证码">
        <div class="row-field">
          <span class="lbl">Provider</span>
          <AppSelect
            v-model="f.mail_provider"
            :options="providerOptions"
            aria-label="邮箱服务提供方"
          />
        </div>
        <div class="row-field">
          <span class="lbl">接口地址</span>
          <AppInput v-model="f.mail_base" mono aria-label="temp-mail 接口地址" />
        </div>
        <div class="row-field">
          <span class="lbl">管理员密码</span>
          <AppInput
            v-model="f.mail_admin_password"
            type="password"
            :placeholder="secretsSet.mail_admin_password ? '已设置，留空表示不修改' : 'ADMIN_PASSWORD'"
            aria-label="temp-mail 管理员密码"
          />
        </div>
        <div class="row-field">
          <span class="lbl">邮箱域名</span>
          <AppInput v-model="f.mail_domain" mono aria-label="邮箱域名" />
        </div>
        <div class="notice info">
          <Icon name="info" :size="15" />
          <span>
            公开建箱接口需要 Turnstile，本平台使用 /admin/new_address + 管理员密码建箱。若返回里没有 jwt，请用 scripts/probe_temp_mail.py 确认真实字段，必要时切到 static_pool。
          </span>
        </div>
      </SettingsSection>

      <SettingsSection icon="clock" title="轮询 / 保活" desc="短信抓取、订单查询与每日保活窗口">
        <div class="row-field">
          <span class="lbl">短信轮询（秒）</span>
          <AppNumber v-model="f.sms_poll_interval" :min="5" :max="300" aria-label="短信轮询间隔" />
        </div>
        <div class="row-field">
          <span class="lbl">订单轮询（秒）</span>
          <AppNumber v-model="f.order_poll_interval" :min="10" :max="600" aria-label="订单轮询间隔" />
        </div>
        <div class="row-field">
          <span class="lbl">前台限流（次/分）</span>
          <AppNumber v-model="f.public_rate_limit" :min="1" :max="60" aria-label="前台限流" />
        </div>
        <div class="row-field">
          <span class="lbl">启用每日保活</span>
          <AppSwitch v-model="f.keepalive_enabled" ariaLabel="启用每日保活" />
        </div>
        <div class="row-field">
          <span class="lbl">保活窗口</span>
          <div class="range">
            <AppInput v-model="f.keepalive_window_start" mono size="sm" aria-label="保活开始时间" />
            <span class="faint">→</span>
            <AppInput v-model="f.keepalive_window_end" mono size="sm" aria-label="保活结束时间" />
          </div>
        </div>
      </SettingsSection>

      <SettingsSection icon="server" title="上游参数" desc="Kitesim 套餐、支付方式与请求节奏">
        <div class="row-field">
          <span class="lbl">$1 试用套餐 ID</span>
          <AppInput
            v-model="f.kitesim_trial_package_id"
            mono
            placeholder="1958014808238002177"
            aria-label="试用套餐 ID"
          />
        </div>
        <div class="row-field">
          <span class="lbl">备用套餐 ID</span>
          <AppInput
            v-model="f.kitesim_fallback_package_id"
            mono
            placeholder="1958014854161436673"
            aria-label="备用套餐 ID"
          />
        </div>
        <div class="row-field">
          <span class="lbl">默认支付方式</span>
          <AppSelect
            v-model="f.kitesim_pay_method_id"
            :options="payMethodOptions"
            aria-label="默认支付方式"
          />
        </div>
        <div class="row-field">
          <span class="lbl">最小请求间隔</span>
          <AppNumber
            v-model="f.kitesim_min_interval_ms"
            :min="0"
            :max="5000"
            suffix="ms"
            aria-label="最小请求间隔"
          />
        </div>
        <div class="row-field">
          <span class="lbl">最大并发</span>
          <AppNumber v-model="f.kitesim_max_concurrency" :min="1" :max="8" aria-label="最大并发" />
        </div>
      </SettingsSection>

      <SettingsSection icon="lock" title="修改管理员密码" desc="修改后需要重新登录">
        <div class="row-field">
          <span class="lbl">原密码</span>
          <AppInput v-model="pwd.old" type="password" aria-label="原密码" />
        </div>
        <div class="row-field">
          <span class="lbl">新密码</span>
          <AppInput v-model="pwd.next" type="password" aria-label="新密码" />
        </div>
        <div class="row-field">
          <span class="lbl" />
          <div>
            <AppButton variant="outline" :loading="changingPwd" @click="changePassword">
              修改密码
            </AppButton>
          </div>
        </div>
      </SettingsSection>

      <div class="save-bar">
        <div class="save-state">
          <span v-if="dirty" class="dot-dirty" aria-hidden="true" />
          <span :class="dirty ? 'warn-text' : 'faint'">
            {{ dirty ? '有未保存的修改' : '配置已同步' }}
          </span>
        </div>
        <div class="save-actions">
          <AppButton variant="ghost" :disabled="!dirty || saving" @click="reset">撤销修改</AppButton>
          <AppButton variant="primary" :loading="saving" :disabled="!dirty" @click="save">
            <template #icon><Icon name="check" :size="15" /></template>
            保存设置
          </AppButton>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useMessage } from 'naive-ui'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import AppNumber from '@/components/AppNumber.vue'
import AppSelect from '@/components/AppSelect.vue'
import AppSwitch from '@/components/AppSwitch.vue'
import Icon from '@/components/Icon.vue'
import SettingsSection from '@/components/SettingsSection.vue'
import { apiGet, apiPost, apiPut, ApiError } from '@/api/client'

interface SettingsForm {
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
  kitesim_pay_method_id: string
  kitesim_min_interval_ms: number
  kitesim_max_concurrency: number
}

function emptySettings(): SettingsForm {
  return {
    tg_enabled: false,
    tg_bot_token: '',
    tg_chat_id: '',
    tg_on_sms: true,
    tg_on_order_paid: true,
    tg_on_register: true,
    tg_on_error: true,
    mail_provider: 'cf_admin_api',
    mail_base: '',
    mail_admin_password: '',
    mail_domain: '',
    sms_poll_interval: 5,
    order_poll_interval: 10,
    public_rate_limit: 6,
    keepalive_enabled: true,
    keepalive_window_start: '02:00',
    keepalive_window_end: '06:00',
    kitesim_trial_package_id: '1958014808238002177',
    kitesim_fallback_package_id: '1958014854161436673',
    kitesim_pay_method_id: '2',
    kitesim_min_interval_ms: 300,
    kitesim_max_concurrency: 2,
  }
}

const message = useMessage()

const loading = ref(true)
const saving = ref(false)
const testing = ref(false)
const changingPwd = ref(false)
const f = ref<SettingsForm>(emptySettings())
const baseline = ref<SettingsForm>(emptySettings())
const snapshot = ref('')
const secretsSet = ref({ tg_bot_token: false, mail_admin_password: false })
const pwd = ref({ old: '', next: '' })

const providerOptions = [
  { label: 'cf_admin_api（推荐）', value: 'cf_admin_api' },
  { label: 'static_pool（预置邮箱池）', value: 'static_pool' },
]

const payMethodOptions = [
  { label: '2 · 支付宝（allinpay）', value: '2' },
  { label: '9 · 香港支付宝（mbpay）', value: '9' },
  { label: '22 · OnlyPay 收银台', value: '22' },
]

function str(data: Record<string, unknown>, key: string, fallback: string): string {
  const v = data[key]
  if (typeof v === 'string') return v
  if (typeof v === 'number') return String(v)
  return fallback
}

function num(data: Record<string, unknown>, key: string, fallback: number): number {
  const v = data[key]
  if (typeof v === 'number' && Number.isFinite(v)) return v
  if (typeof v === 'string' && v.trim() !== '' && Number.isFinite(Number(v))) return Number(v)
  return fallback
}

function bool(data: Record<string, unknown>, key: string, fallback: boolean): boolean {
  const v = data[key]
  if (typeof v === 'boolean') return v
  if (typeof v === 'number') return v !== 0
  if (typeof v === 'string') return v === 'true' || v === '1'
  return fallback
}

function buildValues(): Record<string, unknown> {
  const v: Record<string, unknown> = {
    tg_enabled: f.value.tg_enabled,
    tg_chat_id: f.value.tg_chat_id,
    tg_on_sms: f.value.tg_on_sms,
    tg_on_order_paid: f.value.tg_on_order_paid,
    tg_on_register: f.value.tg_on_register,
    tg_on_error: f.value.tg_on_error,
    mail_provider: f.value.mail_provider,
    mail_base: f.value.mail_base,
    mail_domain: f.value.mail_domain,
    sms_poll_interval: f.value.sms_poll_interval,
    order_poll_interval: f.value.order_poll_interval,
    public_rate_limit: f.value.public_rate_limit,
    keepalive_enabled: f.value.keepalive_enabled,
    keepalive_window_start: f.value.keepalive_window_start,
    keepalive_window_end: f.value.keepalive_window_end,
    kitesim_trial_package_id: f.value.kitesim_trial_package_id,
    kitesim_fallback_package_id: f.value.kitesim_fallback_package_id,
    kitesim_pay_method_id: Number(f.value.kitesim_pay_method_id) || 2,
    kitesim_min_interval_ms: f.value.kitesim_min_interval_ms,
    kitesim_max_concurrency: f.value.kitesim_max_concurrency,
  }
  const token = f.value.tg_bot_token.trim()
  if (token && !token.includes('*')) v.tg_bot_token = token
  const mailPwd = f.value.mail_admin_password.trim()
  if (mailPwd && !mailPwd.includes('*')) v.mail_admin_password = mailPwd
  return v
}

const dirty = computed(() => snapshot.value !== '' && JSON.stringify(buildValues()) !== snapshot.value)

async function load() {
  loading.value = true
  try {
    const data = await apiGet<Record<string, unknown>>('/admin/settings')
    const next = emptySettings()

    next.tg_enabled = bool(data, 'tg_enabled', false)
    const token = str(data, 'tg_bot_token', '')
    next.tg_bot_token = token.includes('*') ? '' : token
    secretsSet.value.tg_bot_token = token !== ''
    next.tg_chat_id = str(data, 'tg_chat_id', '')
    next.tg_on_sms = bool(data, 'tg_on_sms', true)
    next.tg_on_order_paid = bool(data, 'tg_on_order_paid', true)
    next.tg_on_register = bool(data, 'tg_on_register', true)
    next.tg_on_error = bool(data, 'tg_on_error', true)

    next.mail_provider = str(data, 'mail_provider', 'cf_admin_api')
    next.mail_base = str(data, 'mail_base', '')
    const mailPwd = str(data, 'mail_admin_password', '')
    next.mail_admin_password = mailPwd.includes('*') ? '' : mailPwd
    secretsSet.value.mail_admin_password = mailPwd !== ''
    next.mail_domain = str(data, 'mail_domain', '')

    next.sms_poll_interval = num(data, 'sms_poll_interval', 5)
    next.order_poll_interval = num(data, 'order_poll_interval', 10)
    next.public_rate_limit = num(data, 'public_rate_limit', 6)
    next.keepalive_enabled = bool(data, 'keepalive_enabled', true)
    next.keepalive_window_start = str(data, 'keepalive_window_start', '02:00')
    next.keepalive_window_end = str(data, 'keepalive_window_end', '06:00')

    next.kitesim_trial_package_id = str(data, 'kitesim_trial_package_id', '')
    next.kitesim_fallback_package_id = str(data, 'kitesim_fallback_package_id', '')
    next.kitesim_pay_method_id = String(num(data, 'kitesim_pay_method_id', 2))
    next.kitesim_min_interval_ms = num(data, 'kitesim_min_interval_ms', 300)
    next.kitesim_max_concurrency = num(data, 'kitesim_max_concurrency', 2)

    f.value = { ...next }
    baseline.value = { ...next }
    snapshot.value = JSON.stringify(buildValues())
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '加载设置失败')
  } finally {
    loading.value = false
  }
}

function reset() {
  f.value = { ...baseline.value }
}

async function save() {
  if (saving.value || !dirty.value) return
  saving.value = true
  try {
    await apiPut('/admin/settings', { values: buildValues() })
    message.success('已保存')
    await load()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '保存失败')
  } finally {
    saving.value = false
  }
}

async function testTg() {
  if (testing.value) return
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
  changingPwd.value = true
  try {
    await apiPost('/admin/password', {
      old_password: pwd.value.old,
      new_password: pwd.value.next,
    })
    message.success('密码已修改')
    pwd.value = { old: '', next: '' }
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '修改失败')
  } finally {
    changingPwd.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.settings {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
}

.stack {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
}

.row-field {
  display: grid;
  grid-template-columns: 168px minmax(0, 1fr);
  gap: var(--sp-3);
  align-items: center;
}

.lbl {
  font-size: var(--fs-12);
  color: var(--ink-2);
}

.switch-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: var(--sp-2);
  padding-top: 2px;
}

.switch-item {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  padding: 9px 11px;
  border-radius: var(--r-sm);
  background: var(--glass-bg-2);
  border: 1px solid var(--line);
  font-size: var(--fs-12);
  color: var(--ink-2);
  cursor: pointer;
  user-select: none;
  transition: border-color var(--t);
}

.switch-item:hover {
  border-color: var(--acc-line);
}

.range {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
}

.range > * {
  flex: 1;
}

/* sticky save bar */

.save-bar {
  position: sticky;
  bottom: 12px;
  z-index: var(--z-sticky);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-3);
  padding: 11px 15px;
  border-radius: var(--r-md);
  background: var(--surface);
  border: 1px solid var(--line-strong);
  box-shadow: var(--sh-2);
}

.save-state {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  font-size: var(--fs-12);
}

.dot-dirty {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--warn);
  flex: none;
  box-shadow: 0 0 8px -1px var(--warn);
}

.warn-text {
  color: var(--warn);
  font-weight: var(--fw-semibold);
}

.save-actions {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
}

@media (max-width: 640px) {
  .row-field {
    grid-template-columns: 1fr;
    gap: 6px;
  }

  .row-field > .lbl {
    font-size: var(--fs-11);
    font-weight: var(--fw-semibold);
  }

  .save-bar {
    flex-direction: column;
    align-items: stretch;
    gap: 10px;
  }

  .save-actions {
    justify-content: space-between;
  }

  .save-actions .btn {
    flex: 1;
  }
}
</style>
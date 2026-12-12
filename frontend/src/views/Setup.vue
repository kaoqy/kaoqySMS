<template>
  <div class="wrap">
    <n-card class="box">
      <div class="head">
        <div class="logo">kaoqySMS</div>
        <div class="muted sub">首次使用 · 初始化向导（只需填一次，之后都在「设置」里改）</div>
      </div>

      <n-steps :current="step" size="small" class="steps">
        <n-step title="管理员" />
        <n-step title="邮箱接口" />
        <n-step title="完成" />
      </n-steps>

      <n-form v-if="step === 1" label-placement="top">
        <n-form-item label="管理员用户名">
          <n-input v-model:value="form.username" placeholder="admin" />
        </n-form-item>
        <n-form-item label="管理员密码（至少 8 位）">
          <n-input v-model:value="form.password" type="password" show-password-on="click"
                   placeholder="设置一个强密码" />
        </n-form-item>
        <n-form-item label="确认密码">
          <n-input v-model:value="form.password2" type="password" show-password-on="click"
                   @keyup.enter="next" />
        </n-form-item>
        <n-button type="primary" block @click="next">下一步</n-button>
      </n-form>

      <n-form v-else-if="step === 2" label-placement="top">
        <n-alert type="info" :bordered="false" class="tip">
          用来「一键注册账号」时自动建邮箱、收验证码。填写 temp-mail 部署的管理员密码即可
          （公开建箱接口需要人机验证，管理员接口不需要）。可以留空，之后在设置里补。
        </n-alert>
        <n-form-item label="temp-mail 接口地址">
          <n-input v-model:value="form.mail_base" placeholder="https://temp-mail.api.kaoqy.me" />
        </n-form-item>
        <n-form-item label="temp-mail 管理员密码">
          <n-input v-model:value="form.mail_admin_password" type="password"
                   show-password-on="click" placeholder="ADMIN_PASSWORD（可留空）" />
        </n-form-item>
        <n-form-item label="邮箱域名（可留空）">
          <n-input v-model:value="form.mail_domain" placeholder="kaoqy.me" />
        </n-form-item>
        <div class="row">
          <n-button @click="step = 1">上一步</n-button>
          <n-button type="primary" style="flex: 1" :loading="submitting" @click="submit">
            完成初始化
          </n-button>
        </div>
      </n-form>

      <div v-else class="done">
        <n-result status="success" title="初始化完成" description="正在进入后台…" />
      </div>

      <n-alert v-if="error" type="error" :bordered="false" class="err">{{ error }}</n-alert>

      <div class="muted foot">
        所有配置（Telegram / 轮询 / 套餐 / 保活）都能在后台「设置」里随时修改，不需要改 env、不需要重启。
      </div>
    </n-card>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  NAlert, NButton, NCard, NForm, NFormItem, NInput, NResult, NStep, NSteps,
} from 'naive-ui'
import { apiPost, ApiError } from '@/api/client'
import { markAuthed } from '@/router'

const router = useRouter()
const step = ref(1)
const submitting = ref(false)
const error = ref('')
const form = ref({
  username: 'admin',
  password: '',
  password2: '',
  mail_base: 'https://temp-mail.api.kaoqy.me',
  mail_admin_password: '',
  mail_domain: 'kaoqy.me',
})

function next() {
  error.value = ''
  if (!form.value.username.trim()) {
    error.value = '请填写管理员用户名'
    return
  }
  if (form.value.password.length < 8) {
    error.value = '密码至少 8 位'
    return
  }
  if (form.value.password !== form.value.password2) {
    error.value = '两次输入的密码不一致'
    return
  }
  step.value = 2
}

async function submit() {
  if (submitting.value) return
  error.value = ''
  submitting.value = true
  try {
    await apiPost('/public/setup', {
      username: form.value.username.trim(),
      password: form.value.password,
      mail_base: form.value.mail_base.trim(),
      mail_admin_password: form.value.mail_admin_password,
      mail_domain: form.value.mail_domain.trim(),
    })
    step.value = 3
    markAuthed(true)
    window.setTimeout(() => { void router.replace('/admin') }, 800)
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : '初始化失败'
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.wrap { min-height: 100vh; display: flex; align-items: center; justify-content: center; padding: 16px; }
.box { width: 100%; max-width: 460px; }
.head { text-align: center; margin-bottom: 16px; }
.logo { font-size: 22px; font-weight: 800; letter-spacing: 0.5px; }
.sub { font-size: 12px; margin-top: 6px; line-height: 1.6; }
.steps { margin-bottom: 18px; }
.tip { margin-bottom: 14px; font-size: 12px; }
.err { margin-top: 12px; }
.foot { margin-top: 16px; font-size: 11px; line-height: 1.6; text-align: center; }
.done { padding: 12px 0 4px; }
</style>

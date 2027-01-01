<template>
  <AuthFrame>
    <div class="setup">
      <header>
        <p class="eyebrow accent">FIRST RUN</p>
        <h1 class="display-type">初始化信号簿</h1>
        <p class="faint">先建立管理员账号。邮箱接口可以稍后在设置里配置。</p>
      </header>
      <ol class="stages" aria-label="初始化进度" role="list">
        <li v-for="(label, i) in stages" :key="label" :class="{ done: step > i, current: step === i }" :aria-current="step === i ? 'step' : undefined">
          <span class="mono">0{{ i + 1 }}</span>{{ label }}
        </li>
      </ol>
      <h2 ref="stepTitle" class="section-title" tabindex="-1">{{ stepTitles[step] }}</h2>
      <form v-if="step === 0" class="setup-form" @submit.prevent="next">
        <div class="field">
          <label class="field-label" for="setup-user">管理员用户名</label>
          <AppInput v-model="form.username" input-id="setup-user" name="username" autocomplete="username" :maxlength="64" required />
        </div>
        <div class="field">
          <label class="field-label" for="setup-password">新密码</label>
          <AppInput v-model="form.password" input-id="setup-password" name="password" type="password"
            autocomplete="new-password" described-by="password-help" :maxlength="128" required />
          <p id="password-help" class="field-hint">至少 8 个字符。</p>
        </div>
        <div class="field">
          <label class="field-label" for="setup-repeat">确认密码</label>
          <AppInput v-model="form.password2" input-id="setup-repeat" name="confirm-password" type="password" autocomplete="new-password" :maxlength="128" required />
        </div>
        <p v-if="error" class="notice bad" role="alert"><Icon name="alert" :size="17" />{{ error }}</p>
        <AppButton type="submit" variant="primary" size="lg">下一步 <Icon name="arrowRight" :size="17" /></AppButton>
      </form>
      <form v-else-if="step === 1" class="setup-form" @submit.prevent="submit(false)">
        <p class="field-hint">选填。如果你自己部署了 temp-mail，可填写接口和管理员凭据；留空也能完成初始化。</p>
        <div class="field">
          <label class="field-label" for="mail-base">接口地址</label>
          <AppInput v-model="form.mail_base" input-id="mail-base" mono placeholder="https://mail.example.com" :maxlength="255" />
        </div>
        <div class="field">
          <label class="field-label" for="mail-secret">管理员密码</label>
          <AppInput v-model="form.mail_admin_password" input-id="mail-secret" type="password" :maxlength="255" />
        </div>
        <div class="field">
          <label class="field-label" for="mail-domain">邮箱域名</label>
          <AppInput v-model="form.mail_domain" input-id="mail-domain" mono placeholder="example.com" :maxlength="255" />
        </div>
        <p v-if="error" class="notice bad" role="alert"><Icon name="alert" :size="17" />{{ error }}</p>
        <div class="form-actions">
          <AppButton variant="ghost" :disabled="submitting" @click="back"><Icon name="arrowLeft" :size="16" />上一步</AppButton>
          <AppButton variant="outline" :disabled="submitting" @click="submit(true)">跳过邮箱</AppButton>
          <AppButton type="submit" variant="primary" :loading="submitting">完成初始化</AppButton>
        </div>
      </form>
      <div v-else class="setup-form">
        <p class="notice ok" role="status"><Icon name="checkCircle" :size="18" />管理员账号已创建。现在可以进入管理后台。</p>
        <RouterLink class="btn btn-primary btn-lg" to="/admin">进入管理后台<Icon name="arrowRight" :size="17" /></RouterLink>
      </div>
    </div>
    <template #footer><span v-if="version" class="mono">v{{ version }}</span><span v-else>首次启动</span></template>
  </AuthFrame>
</template>

<script setup lang="ts">
import { nextTick, onMounted, onUnmounted, reactive, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import AuthFrame from '@/components/AuthFrame.vue'
import Icon from '@/components/Icon.vue'
import { apiGet, apiPost, ApiError } from '@/api/client'
import type { SetupStatus } from '@/api/types'
import { markAuthed, resetSetupCache } from '@/router'
import { firstError, minLength, required, sameAs } from '@/utils/validation'

const stages = ['管理员', '邮箱接口', '完成'] as const
const stepTitles = ['创建管理员', '连接邮箱服务', '初始化完成'] as const
const router = useRouter()
const step = ref<0 | 1 | 2>(0)
const stepTitle = ref<HTMLHeadingElement | null>(null)
const submitting = ref(false)
const error = ref('')
const version = ref('')
const form = reactive({ username: 'admin', password: '', password2: '', mail_base: '', mail_admin_password: '', mail_domain: '' })
let timer: number | undefined

async function changeStep(value: 0 | 1 | 2) {
  error.value = ''
  step.value = value
  await nextTick()
  stepTitle.value?.focus()
}
function back() { if (!submitting.value) void changeStep(0) }
function next() {
  error.value = firstError(
    required(form.username, '管理员用户名'),
    minLength(form.password, 8, '密码'),
    sameAs(form.password2, form.password, '密码'),
  )
  if (!error.value) void changeStep(1)
}
async function submit(skipMail: boolean) {
  if (submitting.value) return
  error.value = ''
  submitting.value = true
  try {
    await apiPost('/public/setup', {
      username: form.username.trim(), password: form.password,
      mail_base: skipMail ? '' : form.mail_base.trim(),
      mail_admin_password: skipMail ? '' : form.mail_admin_password,
      mail_domain: skipMail ? '' : form.mail_domain.trim(),
    })
    form.password = form.password2 = form.mail_admin_password = ''
    markAuthed(true)
    resetSetupCache()
    await changeStep(2)
    timer = window.setTimeout(() => { void router.replace('/admin') }, 1100)
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : '初始化失败，请稍后重试。'
  } finally { submitting.value = false }
}
onMounted(async () => {
  try { version.value = (await apiGet<SetupStatus>('/public/setup-status')).version } catch { /* optional metadata */ }
})
onUnmounted(() => window.clearTimeout(timer))
</script>

<style scoped>
.setup { display: grid; width: min(100%, 470px); gap: 18px; }
.setup h1 { font-size: clamp(2rem, 5vw, 3.25rem); margin: 6px 0 8px; }
.stages { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); border-block: 1px solid var(--line); }
.stages li { display: grid; gap: 4px; min-width: 0; border-bottom: 2px solid transparent; color: var(--ink-3); padding: 8px clamp(6px, 1.8vw, 13px); font-size: var(--fs-13); }
.stages li + li { border-left: 1px solid var(--line); }
.stages li .mono { color: var(--edition); font-size: var(--fs-11); }
.stages .current { background: var(--acc-soft); border-bottom-color: var(--acc); color: var(--acc); font-weight: 690; }
.stages .done { color: var(--ok); }
.setup-form { display: grid; gap: 13px; }
.form-actions { display: flex; flex-wrap: wrap; gap: 6px; }
.form-actions .btn-primary { flex: 1; }
</style>

<template>
  <AuthFrame>
    <form class="site-auth-form" @submit.prevent="submit">
      <header>
        <p class="eyebrow accent">SITE ACCESS / 02</p>
        <h1 class="display-type">注册站点账号</h1>
        <p class="faint">创建独立的站点账号。注册成功后需要登录，才能兑换号码和查看短信。</p>
      </header>
      <div class="field">
        <label class="field-label" for="site-register-user">用户名</label>
        <AppInput v-model="username" input-id="site-register-user" name="username" autocomplete="username"
          icon="users" described-by="site-register-user-hint" :maxlength="32" :disabled="loading" required />
        <p id="site-register-user-hint" class="field-hint">3–32 个字符，可用英文字母、数字、下划线、连字符和点。</p>
      </div>
      <div class="field">
        <label class="field-label" for="site-register-email">电子邮箱 <span class="faint">（选填）</span></label>
        <AppInput v-model="email" input-id="site-register-email" name="email" autocomplete="email"
          type="email" icon="mail" :maxlength="254" :disabled="loading" />
      </div>
      <div class="field">
        <label class="field-label" for="site-register-password">密码</label>
        <AppInput v-model="password" input-id="site-register-password" name="password" autocomplete="new-password"
          type="password" icon="lock" described-by="site-register-password-hint" :maxlength="128" :disabled="loading" required />
        <p id="site-register-password-hint" class="field-hint">8–128 个字符。请勿与管理员账号或其他网站共用密码。</p>
      </div>
      <div class="field">
        <label class="field-label" for="site-register-confirm">确认密码</label>
        <AppInput v-model="confirmPassword" input-id="site-register-confirm" name="confirm-password" autocomplete="new-password"
          type="password" icon="lock" :maxlength="128" :disabled="loading" required />
      </div>
      <p v-if="error" class="notice bad" role="alert"><Icon name="alert" :size="17" />{{ error }}</p>
      <AppButton type="submit" variant="primary" size="lg" block :loading="loading">
        {{ loading ? '正在注册…' : '创建账号' }}<Icon v-if="!loading" name="arrowRight" :size="16" />
      </AppButton>
      <div class="site-auth-links">
        <RouterLink :to="{ name: 'home' }" class="btn btn-ghost"><Icon name="arrowLeft" :size="15" />返回公开号码目录</RouterLink>
        <RouterLink :to="{ name: 'siteLogin', query: nextQuery }" class="btn btn-ghost">已有账号？登录</RouterLink>
      </div>
    </form>
    <template #footer><span>站点账号不提供管理后台权限</span></template>
  </AuthFrame>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import AuthFrame from '@/components/AuthFrame.vue'
import Icon from '@/components/Icon.vue'
import { ApiError } from '@/api/client'
import { useSiteAuthStore } from '@/stores/siteAuth'
import '@/components/siteDesk/siteAuth.css'

const auth = useSiteAuthStore()
const route = useRoute()
const router = useRouter()
const username = ref('')
const email = ref('')
const password = ref('')
const confirmPassword = ref('')
const loading = ref(false)
const error = ref('')
const nextQuery = computed(() => route.query.next === '/shop' ? { next: '/shop' } : {})
let live = true
onBeforeUnmount(() => { live = false; password.value = confirmPassword.value = '' })

async function submit() {
  if (loading.value) return
  error.value = ''
  const name = username.value.trim()
  if (!/^[A-Za-z0-9_.-]{3,32}$/.test(name)) { error.value = '用户名须为 3–32 个字符，仅可用英文字母、数字、下划线、连字符和点。'; return }
  if (password.value.length < 8 || password.value.length > 128) { error.value = '密码需要 8–128 个字符。'; return }
  if (confirmPassword.value !== password.value) { error.value = '两次输入的密码不一致。'; return }
  loading.value = true
  try {
    await auth.register(name, password.value, email.value.trim() || undefined)
    if (live) await router.replace({ name: 'siteLogin', query: { ...nextQuery.value, registered: '1' } })
  } catch (err) {
    if (live) error.value = err instanceof ApiError && err.status >= 400 && err.status < 500
      ? err.message : '注册失败，请稍后重试。'
  } finally {
    password.value = confirmPassword.value = ''
    loading.value = false
  }
}
</script>

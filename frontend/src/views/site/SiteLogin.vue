<template>
  <AuthFrame>
    <form class="site-auth-form" @submit.prevent="submit">
      <header>
        <p class="eyebrow accent">SITE ACCESS / 01</p>
        <h1 class="display-type">登录站点账号</h1>
        <p class="faint">登录后可兑换号码、查看私人短信。这不是管理员登录入口。</p>
      </header>
      <p v-if="registered" class="notice ok" role="status"><Icon name="checkCircle" :size="17" />注册成功，请使用新账号登录。</p>
      <div class="field">
        <label class="field-label" for="site-login-user">用户名</label>
        <AppInput v-model="username" input-id="site-login-user" name="username" autocomplete="username"
          icon="users" :maxlength="32" :disabled="loading" required />
      </div>
      <div class="field">
        <label class="field-label" for="site-login-password">密码</label>
        <AppInput v-model="password" input-id="site-login-password" name="password" autocomplete="current-password"
          type="password" icon="lock" :maxlength="128" :disabled="loading" required />
      </div>
      <p v-if="error" class="notice bad" role="alert"><Icon name="alert" :size="17" />{{ error }}</p>
      <AppButton type="submit" variant="primary" size="lg" block :loading="loading">
        {{ loading ? '正在登录…' : '登录' }}<Icon v-if="!loading" name="arrowRight" :size="16" />
      </AppButton>
      <div class="site-auth-links">
        <RouterLink :to="{ name: 'home' }" class="btn btn-ghost"><Icon name="arrowLeft" :size="15" />返回公开号码目录</RouterLink>
        <RouterLink :to="{ name: 'siteRegister', query: nextQuery }" class="btn btn-ghost">注册站点账号</RouterLink>
      </div>
    </form>
    <template #footer><span>站点账号与管理员会话独立</span></template>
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
const password = ref('')
const loading = ref(false)
const error = ref('')
const registered = computed(() => route.query.registered === '1')
const nextQuery = computed(() => route.query.next === '/shop' ? { next: '/shop' } : {})
let live = true
onBeforeUnmount(() => { live = false; password.value = '' })

async function submit() {
  if (loading.value) return
  error.value = ''
  const name = username.value.trim()
  if (!name || !password.value) { error.value = '请输入用户名和密码。'; return }
  if (!/^[A-Za-z0-9_.-]{3,32}$/.test(name) || password.value.length < 8) { error.value = '请核对站点用户名和密码。'; return }
  // No raw query value is ever passed to the router as a destination.
  const destination = route.query.next === '/shop' ? 'siteShop' : 'siteMe'
  loading.value = true
  try {
    await auth.login(name, password.value)
    if (live) await router.replace({ name: destination })
  } catch (err) {
    if (live) error.value = err instanceof ApiError && err.status >= 400 && err.status < 500
      ? err.message : '登录失败，请稍后重试。'
  } finally {
    password.value = ''
    loading.value = false
  }
}
</script>

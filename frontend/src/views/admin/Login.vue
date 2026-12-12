<template>
  <AuthFrame>
    <form class="sign-in" @submit.prevent="submit">
      <header>
        <p class="eyebrow accent">ADMIN ACCESS</p>
        <h1 class="display-type">登录工作台</h1>
        <p class="faint">使用初始化时设置的管理员账号登录。</p>
      </header>
      <div class="field">
        <label class="field-label" for="admin-user">管理员用户名</label>
        <AppInput v-model="username" input-id="admin-user" name="username" autocomplete="username" icon="users" :maxlength="64" required />
      </div>
      <div class="field">
        <label class="field-label" for="admin-password">密码</label>
        <AppInput v-model="password" input-id="admin-password" name="password" autocomplete="current-password" type="password" icon="lock" :maxlength="128" required />
      </div>
      <p v-if="error" class="notice bad" role="alert"><Icon name="alert" :size="17" />{{ error }}</p>
      <AppButton type="submit" variant="primary" size="lg" block :loading="loading">登录 <Icon name="arrowRight" :size="16" /></AppButton>
      <RouterLink to="/" class="btn btn-ghost return"><Icon name="arrowLeft" :size="15" />返回号码目录</RouterLink>
    </form>
    <template #footer><span>仅限授权管理员</span></template>
  </AuthFrame>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import AuthFrame from '@/components/AuthFrame.vue'
import Icon from '@/components/Icon.vue'
import { ApiError } from '@/api/client'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const username = ref('admin')
const password = ref('')
const loading = ref(false)
const error = ref('')
async function submit() {
  if (loading.value) return
  error.value = ''
  const name = username.value.trim()
  if (!name || !password.value) { error.value = '请输入用户名和密码。'; return }
  loading.value = true
  try {
    await auth.login(name, password.value)
    password.value = ''
    const next = route.query.next
    const destination = typeof next === 'string' && /^\/admin(?:[/?#]|$)/.test(next) && !next.startsWith('/admin/login') ? next : '/admin'
    await router.replace(destination)
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : '登录失败，请稍后重试。'
  } finally { loading.value = false }
}
</script>

<style scoped>
.sign-in { width: min(100%, 410px); display: grid; gap: 16px; }
header { margin-bottom: 9px; }
header h1 { margin: 6px 0 8px; font-size: clamp(2.1rem, 5vw, 3.2rem); }
.return { justify-self: start; padding-left: 0; }
</style>

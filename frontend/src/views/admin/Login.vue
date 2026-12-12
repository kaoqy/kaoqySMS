<template>
  <div class="wrap">
    <n-card class="box" title="kaoqySMS 管理登录">
      <n-form @submit.prevent="submit">
        <n-form-item label="用户名">
          <n-input v-model:value="username" placeholder="admin" autofocus />
        </n-form-item>
        <n-form-item label="密码">
          <n-input v-model:value="password" type="password" show-password-on="click"
                   placeholder="密码" @keyup.enter="submit" />
        </n-form-item>
        <n-button type="primary" block :loading="loading" @click="submit">登录</n-button>
      </n-form>
      <n-alert v-if="error" type="error" class="err" :bordered="false">{{ error }}</n-alert>
      <n-alert v-if="needsSetup" type="warning" class="err" :bordered="false">
        系统还没有初始化，去 <a href="/setup">初始化向导</a> 创建管理员
      </n-alert>
    </n-card>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NAlert, NButton, NCard, NForm, NFormItem, NInput } from 'naive-ui'
import { apiGet, ApiError } from '@/api/client'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()
const username = ref('admin')
const password = ref('')
const loading = ref(false)
const error = ref('')
const needsSetup = ref(false)

onMounted(async () => {
  try {
    const data = await apiGet<{ needs_setup: boolean }>('/public/setup-status')
    needsSetup.value = data.needs_setup
  } catch {
    needsSetup.value = false
  }
})

async function submit() {
  if (loading.value) return
  error.value = ''
  loading.value = true
  try {
    await auth.login(username.value.trim(), password.value)
    const next = typeof route.query.next === 'string' ? route.query.next : '/admin'
    await router.replace(next)
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : '登录失败'
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.wrap { min-height: 100vh; display: flex; align-items: center; justify-content: center; padding: 16px; }
.box { width: 100%; max-width: 380px; }
.err { margin-top: 12px; }
</style>

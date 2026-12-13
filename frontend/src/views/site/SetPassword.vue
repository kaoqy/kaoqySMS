<template>
  <AuthFrame>
    <form class="site-auth-form" @submit.prevent="submit">
      <header>
        <p class="eyebrow accent">SITE ACCESS / 03</p>
        <h1 class="display-type">设置站点密码</h1>
        <p class="faint">NodeLoc 已验证你的账号。设置一个仅用于本站的密码后，才能进入用户主页。</p>
      </header>

      <div class="identity-card">
        <span class="identity-mark" aria-hidden="true"><Icon name="checkCircle" :size="18" /></span>
        <div>
          <strong class="mono">{{ auth.username || '站点账号' }}</strong>
          <p v-if="auth.email" class="faint">{{ auth.email }}</p>
          <p v-else class="faint">NodeLoc 账号已连接</p>
        </div>
      </div>

      <div class="field">
        <label class="field-label" for="site-set-password">新密码</label>
        <AppInput v-model="password" input-id="site-set-password" name="new-password" type="password" icon="lock"
          autocomplete="new-password" described-by="site-set-password-hint" :maxlength="128" :disabled="busy" required />
        <p id="site-set-password-hint" class="field-hint">8–128 个字符。此密码只用于本部署的站点登录。</p>
      </div>
      <div class="field">
        <label class="field-label" for="site-set-password-confirm">确认密码</label>
        <AppInput v-model="confirmPassword" input-id="site-set-password-confirm" name="confirm-password" type="password"
          icon="lock" autocomplete="new-password" :maxlength="128" :disabled="busy" required />
      </div>

      <p v-if="error" class="notice bad" role="alert"><Icon name="alert" :size="17" />{{ error }}</p>
      <AppButton type="submit" variant="primary" size="lg" block :loading="busy">
        {{ busy ? '正在保存…' : '保存密码并进入' }}<Icon v-if="!busy" name="arrowRight" :size="16" />
      </AppButton>
      <p class="faint site-auth-note">设置完成后，你仍可以随时用 NodeLoc 登录；站点密码也可用于普通登录。</p>
    </form>
    <template #footer><span>仅此一步完成后才能使用私人号码与短信</span></template>
  </AuthFrame>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import AuthFrame from '@/components/AuthFrame.vue'
import Icon from '@/components/Icon.vue'
import { apiPost, ApiError } from '@/api/client'
import { useSiteAuthStore } from '@/stores/siteAuth'
import '@/components/siteDesk/siteAuth.css'

const auth = useSiteAuthStore()
const route = useRoute()
const router = useRouter()
const password = ref('')
const confirmPassword = ref('')
const busy = ref(false)
const error = ref('')
const next = computed(() => route.query.next === '/shop' ? '/shop' : '/me')

function clear() {
  password.value = ''
  confirmPassword.value = ''
}

async function submit() {
  if (busy.value) return
  error.value = ''
  if (password.value.length < 8 || password.value.length > 128) {
    error.value = '密码需要 8–128 个字符。'
    return
  }
  if (confirmPassword.value !== password.value) {
    error.value = '两次输入的密码不一致。'
    return
  }
  busy.value = true
  try {
    await apiPost('/site/complete-password', { new_password: password.value })
    await auth.me()
    clear()
    await router.replace(next.value)
  } catch (err) {
    if (err instanceof ApiError && err.code === 'PASSWORD_ALREADY_SET') {
      await auth.me()
      await router.replace(next.value)
      return
    }
    error.value = err instanceof ApiError && err.status >= 400 && err.status < 500
      ? err.message
      : '未能保存密码，请稍后重试。'
  } finally {
    clear()
    busy.value = false
  }
}

onMounted(async () => {
  const ok = await auth.me()
  if (!ok) {
    await router.replace({ name: 'siteLogin', query: { next: '/me' } })
    return
  }
  if (!auth.needsPassword) await router.replace(next.value)
})
</script>

<style scoped>
.identity-card {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  padding: 11px 13px;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--acc-soft-2);
  overflow-wrap: anywhere;
}
.identity-mark { color: var(--ok); flex: none; }
.identity-card strong { display: block; }
.site-auth-note { font-size: var(--fs-12); line-height: var(--lh-snug); }
</style>

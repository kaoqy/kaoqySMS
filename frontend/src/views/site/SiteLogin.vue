<template>
  <AuthFrame>
    <form class="site-auth-form" @submit.prevent="submit">
      <header>
        <p class="eyebrow accent">SITE ACCESS / 01</p>
        <h1 class="display-type">登录站点账号</h1>
        <p class="faint">登录后可兑换号码、查看私人短信。这不是管理员登录入口。</p>
      </header>
      <p v-if="registered" class="notice ok" role="status"><Icon name="checkCircle" :size="17" />注册成功，请使用新账号登录。</p>
      <p v-if="oauthMessage" class="notice bad" role="alert"><Icon name="alert" :size="17" />{{ oauthMessage }}</p>
      <template v-if="oauthStatus?.enabled">
        <AppButton variant="outline" size="lg" block :loading="oauthLoading" @click="startOAuth">
          <template #icon><Icon name="globe" :size="17" /></template>
          使用 {{ oauthStatus.provider }} 账号登录
        </AppButton>
        <p class="oauth-note">使用 NodeLoc 授权登录，首次进入需要设置本站密码。</p>
        <div class="oauth-divider" aria-hidden="true"><span>或使用站点密码</span></div>
      </template>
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
      <TurnstileWidget v-if="turnstile?.enabled" ref="turnstileRef" :site-key="turnstile.site_key"
        @update:token="turnstileToken = $event" />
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
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import AuthFrame from '@/components/AuthFrame.vue'
import Icon from '@/components/Icon.vue'
import { apiGet, ApiError } from '@/api/client'
import TurnstileWidget from '@/components/TurnstileWidget.vue'
import type { SiteOAuthStatus, TurnstileStatus } from '@/api/siteTypes'
import { useSiteAuthStore } from '@/stores/siteAuth'
import '@/components/siteDesk/siteAuth.css'

const auth = useSiteAuthStore()
const route = useRoute()
const router = useRouter()
const username = ref('')
const password = ref('')
const loading = ref(false)
const error = ref('')
const oauthStatus = ref<SiteOAuthStatus | null>(null)
const oauthLoading = ref(false)
const turnstile = ref<TurnstileStatus | null>(null)
const turnstileToken = ref('')
const turnstileRef = ref<InstanceType<typeof TurnstileWidget> | null>(null)
const registered = computed(() => route.query.registered === '1')
const nextQuery = computed(() => route.query.next === '/shop' ? { next: '/shop' } : {})

const oauthNext = computed(() => route.query.next === '/shop' ? '/shop' : '/me')
const oauthMessage = computed(() => {
  const code = route.query.oauth_error
  if (typeof code !== 'string') return ''
  return {
    access_denied: '已取消 NodeLoc 授权。',
    state: '登录请求已过期，请重新发起 NodeLoc 登录。',
    disabled: '管理员尚未启用 NodeLoc 登录。',
    invalid_request: 'NodeLoc 返回的登录请求不完整，请重试。',
    identity_conflict: '该 NodeLoc 账号与现有站点账号冲突，请联系管理员。',
    provider_unavailable: '暂时无法连接 NodeLoc，请稍后重试。',
    provider_invalid: 'NodeLoc 返回了无法识别的响应，请稍后重试。',
    token_unavailable: '无法完成 NodeLoc 授权，请稍后重试。',
    token_rejected: 'NodeLoc 授权已失效，请重新登录。',
    token_invalid: 'NodeLoc 授权响应不完整，请重新登录。',
    id_token_algorithm: 'NodeLoc 返回的令牌算法不受支持，请联系管理员。',
    jwks_invalid: '暂时无法验证 NodeLoc 登录签名，请稍后重试。',
    id_token_invalid: 'NodeLoc 登录签名验证失败，请重新登录。',
    nonce_mismatch: 'NodeLoc 登录校验失败，请重新发起。',
    subject_mismatch: 'NodeLoc 返回的账号信息不一致，请重新登录。',
  }[code] || 'NodeLoc 登录未完成，请重试。'
})
let live = true
onBeforeUnmount(() => { live = false; password.value = '' })
onMounted(async () => {
  const [oauth, captcha] = await Promise.allSettled([
    apiGet<SiteOAuthStatus>('/site/oauth/nodeloc/status'),
    apiGet<TurnstileStatus>('/public/turnstile'),
  ])
  if (!live) return
  oauthStatus.value = oauth.status === 'fulfilled' ? oauth.value : null
  turnstile.value = captcha.status === 'fulfilled' ? captcha.value : null
})
function startOAuth() {
  if (oauthLoading.value || !oauthStatus.value?.enabled) return
  oauthLoading.value = true
  window.location.assign(`/api/site/oauth/nodeloc/start?next=${encodeURIComponent(oauthNext.value)}`)
}

async function submit() {
  if (loading.value) return
  error.value = ''
  const name = username.value.trim()
  if (!name || !password.value) { error.value = '请输入用户名和密码。'; return }
  if (!/^[A-Za-z0-9_.-]{3,32}$/.test(name) || password.value.length < 8) { error.value = '请核对站点用户名和密码。'; return }
  if (turnstile.value?.enabled && !turnstileToken.value) {
    error.value = '请先完成人机验证。'
    return
  }
  // No raw query value is ever passed to the router as a destination.
  const destination = route.query.next === '/shop' ? 'siteShop' : 'siteMe'
  loading.value = true
  try {
    await auth.login(name, password.value, turnstileToken.value)
    if (live) await router.replace({ name: destination })
  } catch (err) {
    turnstileRef.value?.reset()
    if (live) error.value = err instanceof ApiError && err.status >= 400 && err.status < 500
      ? err.message : '登录失败，请稍后重试。'
  } finally {
    password.value = ''
    loading.value = false
  }
}
</script>

<style scoped>
.oauth-note { margin-top: -8px; color: var(--ink-3); font-size: var(--fs-12); }
.oauth-divider {
  display: flex;
  align-items: center;
  gap: 10px;
  color: var(--ink-3);
  font-size: var(--fs-12);
}
.oauth-divider::before, .oauth-divider::after {
  content: '';
  flex: 1;
  height: 1px;
  background: var(--line);
}
</style>

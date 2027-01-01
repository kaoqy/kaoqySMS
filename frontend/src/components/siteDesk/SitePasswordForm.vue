<template>
  <section class="card panel sd-stack security-panel" aria-labelledby="site-password-heading">
    <header>
      <p class="eyebrow accent">ACCOUNT SECURITY</p>
      <h2 id="site-password-heading" class="section-title">修改站点密码</h2>
      <p class="sd-note">修改成功后，当前站点会话会更新。此操作不会更改管理员密码。</p>
    </header>
    <form class="sd-stack security-form" @submit.prevent="save">
      <div class="field">
        <label class="field-label" for="site-pass-current">当前密码</label>
        <AppInput v-model="oldPassword" input-id="site-pass-current" name="current-password" type="password"
          icon="lock" autocomplete="current-password" :maxlength="128" :disabled="busy" required />
      </div>
      <div class="field">
        <label class="field-label" for="site-pass-new">新密码</label>
        <AppInput v-model="newPassword" input-id="site-pass-new" name="new-password" type="password" icon="key"
          autocomplete="new-password" described-by="site-pass-hint" :maxlength="128" :disabled="busy" required />
        <p id="site-pass-hint" class="field-hint">使用 8–128 个字符，不要复用其他账号的密码。</p>
        <div v-if="newPassword" class="strength" role="status">
          <span class="strength-bars" aria-hidden="true"><i :class="{ on: strength >= 1 }" /><i :class="{ on: strength >= 2 }" /><i :class="{ on: strength >= 3 }" /></span>
          <span>强度：{{ ['—', '弱', '中', '强'][strength] }}</span>
        </div>
      </div>
      <div class="field">
        <label class="field-label" for="site-pass-confirm">确认新密码</label>
        <AppInput v-model="confirmPassword" input-id="site-pass-confirm" name="confirm-password" type="password"
          icon="key" autocomplete="new-password" :maxlength="128" :disabled="busy" required />
      </div>
      <p v-if="error" class="notice bad" role="alert"><Icon name="alert" :size="17" />{{ error }}</p>
      <p v-else-if="saved" class="notice ok" role="status"><Icon name="checkCircle" :size="17" />站点密码已修改，当前会话已更新。</p>
      <div class="sd-actions"><AppButton type="submit" variant="primary" :loading="busy">{{ busy ? '正在修改…' : '修改密码' }}</AppButton></div>
    </form>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import Icon from '@/components/Icon.vue'
import { apiPost, ApiError } from '@/api/client'
import { passwordStrength } from '@/utils/validation'

const emit = defineEmits<{ fail: [error: unknown] }>()
const oldPassword = ref('')
const newPassword = ref('')
const confirmPassword = ref('')
const busy = ref(false)
const error = ref('')
const saved = ref(false)
const strength = computed(() => passwordStrength(newPassword.value))
let live = true
function clear() { oldPassword.value = newPassword.value = confirmPassword.value = '' }

async function save() {
  if (busy.value) return
  saved.value = false
  error.value = ''
  if (oldPassword.value.length < 8 || oldPassword.value.length > 128) { error.value = '请输入 8–128 个字符的当前密码。'; return }
  if (newPassword.value.length < 8 || newPassword.value.length > 128) { error.value = '新密码需要 8–128 个字符。'; return }
  if (confirmPassword.value !== newPassword.value) { error.value = '两次输入的新密码不一致。'; return }
  busy.value = true
  try {
    await apiPost('/site/change-password', { old_password: oldPassword.value, new_password: newPassword.value })
    if (live) saved.value = true
  } catch (err) {
    if (!live) return
    // Errors from a credential endpoint should not render anything from submitted passwords.
    error.value = err instanceof ApiError && err.status === 429 ? '请求过于频繁，请稍后重试。'
      : err instanceof ApiError && err.status === 400 && err.code === 'AUTH_FAILED' ? '当前密码不正确。'
      : '未能确认密码已修改，请核对当前密码或稍后重试。'
    emit('fail', err)
  } finally { clear(); busy.value = false }
}
onBeforeUnmount(() => { live = false; clear() })
</script>

<style scoped>
.security-panel { max-width: 700px; }
.security-panel header { padding-bottom: 11px; border-bottom: 1px solid var(--line); }
.security-panel h2 { margin: 3px 0 5px; }
.security-form { max-width: 470px; }
.strength { display: flex; align-items: center; gap: 9px; color: var(--ink-3); font-size: var(--fs-12); }
.strength-bars { display: inline-flex; gap: 4px; }
.strength-bars i { width: 34px; height: 5px; border-radius: var(--r-full); background: var(--muted-surface-2); transition: background var(--t); }
.strength-bars i.on:nth-child(1) { background: var(--warn); }
.strength-bars i.on:nth-child(2) { background: var(--edition); }
.strength-bars i.on:nth-child(3) { background: var(--ok); }
</style>

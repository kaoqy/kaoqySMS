<template>
  <div class="settings-sheet">
    <DeskSettingsSection section-id="settings-password" index="11 / SECURITY" title="管理员密码" description="单独提交密码修改，不会保存上方未提交的设置。">
      <form class="password-form" @submit.prevent="changePassword">
        <div class="form-grid">
          <div class="settings-field"><span>原密码</span><AppInput v-model="pwd.old" type="password" autocomplete="current-password" ariaLabel="原密码" :disabled="changingPwd" /></div>
          <div class="settings-field"><span>新密码</span><AppInput v-model="pwd.next" type="password" autocomplete="new-password" ariaLabel="新密码" :disabled="changingPwd" /></div>
        </div>
        <div class="inline-actions"><AppButton type="submit" variant="outline" :loading="changingPwd">修改密码</AppButton></div>
        <p v-if="passwordResult" class="notice" :class="passwordTone" :role="passwordTone === 'bad' ? 'alert' : 'status'">{{ passwordResult }}</p>
      </form>
    </DeskSettingsSection>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import DeskSettingsSection from '@/components/admin/DeskSettingsSection.vue'
import { apiPost, ApiError } from '@/api/client'

const changingPwd = ref(false)
const passwordResult = ref('')
const passwordTone = ref<'ok' | 'bad'>('ok')
const pwd = ref({ old: '', next: '' })

async function changePassword() {
  if (changingPwd.value) return
  if (!pwd.value.old || !pwd.value.next) {
    passwordTone.value = 'bad'
    passwordResult.value = '请填写原密码和新密码。'
    return
  }
  changingPwd.value = true
  passwordResult.value = ''
  try {
    await apiPost('/admin/password', {
      old_password: pwd.value.old,
      new_password: pwd.value.next,
    })
    pwd.value = { old: '', next: '' }
    passwordTone.value = 'ok'
    passwordResult.value = '密码已修改，下次登录时请使用新密码。'
  } catch (err) {
    passwordTone.value = 'bad'
    passwordResult.value = err instanceof ApiError ? err.message : '修改密码失败'
  } finally {
    changingPwd.value = false
  }
}
</script>

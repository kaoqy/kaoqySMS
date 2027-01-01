<template>
  <AppModal v-model="showPwd" title="账号密码" :subtitle="pwdTarget?.email">
    <p class="faint form-hint">查看明文密码会记入审计日志，请勿在公共环境展示。</p>
    <DeskState v-if="pwdLoading" kind="loading" title="正在读取密码…" icon="lock" />
    <DeskState v-else-if="pwdError" kind="error" title="无法读取密码" :hint="pwdError">
      <template #action><AppButton variant="outline" size="sm" @click="fetchPassword">重试</AppButton></template>
    </DeskState>
    <dl v-else-if="pwd" class="password-values">
      <div><dt>邮箱</dt><dd class="value-row"><span class="mono">{{ pwd.email }}</span><CopyButton :text="pwd.email" label="复制邮箱" /></dd></div>
      <div><dt>明文密码</dt><dd class="value-row"><strong class="mono">{{ pwd.password }}</strong><CopyButton :text="pwd.password" label="复制密码" /></dd></div>
    </dl>
    <AppButton v-else variant="outline" class="reveal-button" @click="fetchPassword">
      <template #icon><Icon name="eye" :size="15" /></template>显示明文密码
    </AppButton>
    <template #footer><AppButton variant="ghost" @click="showPwd = false">关闭</AppButton></template>
  </AppModal>

  <AddAccountModal :state="state" />
</template>

<script setup lang="ts">
import AppButton from '@/components/AppButton.vue'
import AppModal from '@/components/AppModal.vue'
import CopyButton from '@/components/CopyButton.vue'
import DeskState from '@/components/admin/DeskState.vue'
import Icon from '@/components/Icon.vue'
import AddAccountModal from './AddAccountModal.vue'
import type { useAccountForms } from '@/composables/useAccountForms'

const props = defineProps<{ state: ReturnType<typeof useAccountForms> }>()
const { showPwd, pwdLoading, pwdError, pwd, pwdTarget, fetchPassword } = props.state
</script>

<style scoped>
.form-hint { font-size: var(--fs-12, 12px); }
.password-values { margin: 0; overflow-wrap: anywhere; }
.password-values > div { padding-block: 8px; border-top: 1px solid var(--line); }
.password-values dt { color: var(--ink-3); }
.password-values dd { margin: 0; }
.value-row { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; }
.value-row :is(strong, span) { min-width: 0; }
.reveal-button { align-self: flex-start; }
</style>

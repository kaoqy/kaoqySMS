<template>
  <li class="account-row">
    <div class="account-id">
      <button type="button" class="account-link mono" aria-haspopup="dialog" :aria-label="`查看账号 ${account.email} 的详情`" @click="emit('open', account)">{{ account.email }}</button>
      <div class="account-tags">
        <span class="faint mono">#{{ account.id }}</span>
        <ProviderBadge :provider="account.provider" :name="providerName" />
        <StatusTag :status="account.status" />
        <span v-if="account.has_password" class="faint">已存密码</span>
        <span v-if="account.has_token" class="faint">已存 Token</span>
        <span class="faint">{{ account.proxy_id == null ? '直连' : (account.proxy_name || `代理 #${account.proxy_id}`) }}</span>
        <span class="faint">{{ account.numbers_count || 0 }} 个号码</span>
      </div>
      <p v-if="account.note" class="faint account-note">备注：{{ account.note }}</p>
    </div>
    <div class="account-status">
      <div class="activity-fields faint">
        <span>余额 <strong class="mono">{{ balanceText }}</strong></span>
        <span>登录 <strong class="mono">{{ shortTime(account.last_login_at) }}</strong></span>
        <span>保活 <strong class="mono">{{ shortTime(account.next_keepalive_at) }}</strong></span>
      </div>
      <p v-if="account.register_state !== 'none'" class="registration">
        <span>注册：{{ registerLabel(account.register_state) }}</span>
        <span v-if="dialPending" class="faint mono">{{ dialRegisterProgress(account.register_state) }}/4</span>
        <span v-else-if="registerProgress(account.register_state) > 0" class="faint mono">{{ registerProgress(account.register_state) }}/{{ REGISTER_STEPS.length }}</span>
      </p>
      <p v-if="account.last_error" class="row-error"><Icon name="alert" :size="14" /><span>最近错误：{{ account.last_error }}</span></p>
    </div>
    <div class="account-actions list-actions">
      <AppButton v-if="dialPending" size="sm" variant="primary" :disabled="!!busy"
        :aria-label="`继续注册 Dial 账号 ${account.email}`" @click="emit('continue', account)">继续注册</AppButton>
      <AppButton size="sm" variant="outline" :loading="busy === `sync:${account.id}`" :disabled="!!busy" :aria-label="`同步 ${account.email} 的号码`" @click="emit('sync', account)">同步号码</AppButton>
      <AppButton size="sm" variant="ghost" :loading="busy === `relogin:${account.id}`" :disabled="!!busy" @click="emit('relogin', account)">重新登录</AppButton>
      <AppButton size="sm" variant="ghost" aria-haspopup="dialog" @click="emit('open', account)">详情与管理</AppButton>
    </div>
  </li>
</template>

<script setup lang="ts">
import AppButton from '@/components/AppButton.vue'
import Icon from '@/components/Icon.vue'
import StatusTag from '@/components/StatusTag.vue'
import ProviderBadge from '@/components/admin/ProviderBadge.vue'
import type { Account } from '@/api/types'
import { computed } from 'vue'
import { REGISTER_STEPS, registerLabel, registerProgress } from '@/utils/labels'
import { dialRegisterProgress, isDialPending, isDialProvider } from '@/utils/dial'
import { shortTime } from '@/utils/time'

const props = defineProps<{ account: Account; busy: string | null; providerName?: string }>()
const emit = defineEmits<{
  open: [account: Account]
  sync: [account: Account]
  relogin: [account: Account]
  continue: [account: Account]
}>()
const dialPending = computed(() => isDialPending(props.account))
const balanceText = computed(() => {
  const balance = props.account.balance
  if (balance === null || balance === undefined) return '—'
  return isDialProvider(props.account.provider) ? `$${Number(balance).toFixed(2)}` : String(balance)
})
</script>

<style scoped>
.account-row {
  display: grid; grid-template-columns: var(--account-columns); gap: 5px 12px;
  padding-inline: var(--account-pad); min-width: 0;
  align-items: start; padding-block: 8px; overflow-wrap: anywhere;
}
.account-row + .account-row { border-top: 1px solid var(--line); }
.account-actions, .account-tags, .activity-fields { display: flex; flex-wrap: wrap; align-items: center; gap: 3px 7px; min-width: 0; }
.account-tags, .activity-fields, .account-note, .registration, .row-error { font-size: var(--fs-12, 12px); }
.account-link { text-align: start; color: var(--acc); border: 0; padding: 0; background: none; max-width: 100%; min-height: 40px; padding-block: 4px; font-size: var(--fs-14, 14px); font-weight: 700; cursor: pointer; overflow-wrap: anywhere; }
.account-link:hover { text-decoration: underline; text-underline-offset: 3px; }
.account-note, .registration, .row-error { margin-top: 5px; }
.activity-fields strong { color: var(--ink-2); font-weight: 600; }
.registration { display: flex; flex-wrap: wrap; gap: 0 8px; }
.row-error { display: flex; align-items: flex-start; gap: 6px; color: var(--bad); }
.row-error svg { flex: none; margin-top: 2px; }
.list-actions { justify-content: flex-start; }

@container (max-width: 820px) {
  .list-actions { grid-column: 1 / -1; }
}
@container (max-width: 560px) {
  .list-actions { border-top: 1px solid var(--line); padding-top: 7px; }
}
@media (pointer: coarse) { .account-actions .btn { min-height: 44px; } }
</style>

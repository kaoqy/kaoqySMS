<template>
  <AppModal :model-value="showDetail" title="账号详情" :subtitle="detailEmail" wide
    :close-on-backdrop="!proxySaving" @update:model-value="(open) => { if (!proxySaving) showDetail = open }">
    <DeskState v-if="detailLoading" kind="loading" icon="clock" title="正在读取账号资料…" />
    <DeskState v-else-if="detailError" kind="error" title="无法读取账号资料" :hint="detailError">
      <template #action><AppButton variant="outline" size="sm" @click="openDetail(detailId, detailEmail)">重试</AppButton></template>
    </DeskState>
    <div v-else-if="detail" class="detail">
      <header class="detail-summary">
        <div class="account-tags">
          <ProviderBadge :provider="detail.provider" :name="providerNameOf?.(detail.provider)" />
          <StatusTag :status="detail.status" />
          <span class="mono faint">#{{ detail.id }}</span>
          <span v-if="detail.upstream_user_id ?? detail.kitesim_user_id" class="faint">UID <span class="mono">{{ detail.upstream_user_id ?? detail.kitesim_user_id }}</span></span>
        </div>
        <dl class="detail-stats">
          <div><dt>账号余额</dt><dd class="mono">{{ detail.balance ?? '—' }}</dd></div>
          <div><dt>最近登录</dt><dd class="mono">{{ shortTime(detail.last_login_at) }}</dd></div>
          <div><dt>下次保活</dt><dd class="mono">{{ shortTime(detail.next_keepalive_at) }}</dd></div>
        </dl>
        <p v-if="detail.last_error" class="notice bad" role="alert">{{ detail.last_error }}</p>
        <div class="account-actions">
          <AppButton variant="primary" size="sm" :loading="busy === `sync:${detail.id}`" :disabled="!!busy || proxySaving" @click="sync(detail)">同步号码</AppButton>
          <AppButton variant="outline" size="sm" :loading="busy === `relogin:${detail.id}`" :disabled="!!busy || proxySaving" @click="relogin(detail)">重新登录</AppButton>
          <AppButton variant="outline" size="sm" :loading="busy === `verify:${detail.id}`" :disabled="!!busy || proxySaving" @click="verify(detail)">验证 Token</AppButton>
          <AppButton variant="ghost" size="sm" @click="emit('open-password', detail)">
            <template #icon><Icon name="eye" :size="15" /></template>查看密码
          </AppButton>
        </div>
        <p v-if="detailActionResult" class="notice" :class="detailActionTone" :role="detailActionTone === 'bad' ? 'alert' : 'status'">{{ detailActionResult }}</p>
      </header>

      <section class="detail-section" aria-labelledby="account-phone-list">
        <h4 id="account-phone-list">已购号码 <span class="faint mono">{{ detail.numbers.length }}</span></h4>
        <ul v-if="detail.numbers.length" class="related-list" role="list">
          <li v-for="n in detail.numbers" :key="n.id">
            <RouterLink :to="`/admin/numbers/${n.id}`" class="mono related-link" @click="showDetail = false">{{ formatPhone(n.phone_display) }}</RouterLink>
            <StatusTag :status="n.status" />
            <span v-if="n.is_public" class="faint">已公开</span>
            <span v-if="n.expire_at" class="faint mono">{{ shortTime(n.expire_at, 'upstream') }} 到期</span>
          </li>
        </ul>
        <p v-else class="faint">本地没有该账号的已购号码，可使用「同步号码」更新清单。</p>
      </section>

      <form class="detail-section edit-form" @submit.prevent="saveEdit">
        <h4>账号资料</h4>
        <div class="field-grid">
          <div class="form-field"><span>状态</span><AppSelect v-model="edit.status" :options="STATUS_OPTIONS" ariaLabel="账号状态" /></div>
          <div class="form-field"><span>备注</span><AppInput v-model="edit.note" placeholder="选填" aria-label="账号备注" :disabled="saving" /></div>
        </div>
        <div class="account-actions">
          <AppButton type="submit" variant="outline" size="sm" :loading="saving" :disabled="!!busy || proxySaving">保存修改</AppButton>
          <AppButton variant="danger" size="sm" :loading="busy === `delete:${detail.id}`" :disabled="!!busy || saving || proxySaving" @click="confirmRemove(detail)">删除账号</AppButton>
        </div>
        <p v-if="detailSaveError" class="notice bad" role="alert">{{ detailSaveError }}</p>
      </form>

      <form class="detail-section edit-form" aria-labelledby="account-proxy-title" @submit.prevent="saveProxy">
        <h4 id="account-proxy-title">SOCKS5 代理</h4>
        <p v-if="proxyLoadError" class="notice bad" role="alert">{{ proxyLoadError }}</p>
        <div v-if="proxyLoadError" class="account-actions">
          <AppButton size="sm" variant="outline" @click="retryProxyOptions">重试读取代理</AppButton>
        </div>
        <p v-else-if="proxyLoading" class="faint form-hint" role="status">正在读取代理选项…</p>
        <template v-else>
          <div class="form-field">
            <label for="account-proxy-select">账号连接方式</label>
            <select id="account-proxy-select" ref="proxySelect" v-model="selectedProxy" class="form-select"
              aria-describedby="account-proxy-help" :disabled="proxySaving || saving || !!busy">
              <option value="">直连（不使用代理）</option>
              <option v-if="unavailableProxy" :value="String(unavailableProxy.id)" disabled>{{ unavailableProxy.label }}</option>
              <option v-for="proxy in proxyOptions" :key="proxy.id" :value="String(proxy.id)">
                {{ proxy.name }} · #{{ proxy.id }} · {{ proxyEndpoint(proxy) }}
              </option>
            </select>
          </div>
          <p id="account-proxy-help" class="faint form-hint">绑定后，登录、保活、选号、订单和短信均使用该代理。代理不可用时不会自动切换为直连。</p>
          <p v-if="!proxyOptions.length" class="faint form-hint">没有可选的已启用代理。可先前往代理管理启用或添加。</p>
          <div class="account-actions">
            <AppButton type="submit" variant="outline" size="sm" :loading="proxySaving"
              :disabled="saving || !!busy || !proxyChanged">保存代理绑定</AppButton>
            <RouterLink to="/admin/proxies" class="btn btn-ghost btn-sm" @click="showDetail = false">管理代理</RouterLink>
          </div>
        </template>
        <p v-if="proxyFeedback" class="notice" :class="proxyFeedback.tone" :role="proxyFeedback.tone === 'bad' ? 'alert' : 'status'">{{ proxyFeedback.text }}</p>
      </form>
    </div>
  </AppModal>

  <AppModal v-model="showRemove" title="删除账号？" :subtitle="removeTarget?.email" :close-on-backdrop="false">
    <p>删除后无法撤销。仍有生效号码的账号不能在此处删除。</p>
    <template #footer>
      <AppButton variant="ghost" @click="showRemove = false">保留账号</AppButton>
      <AppButton variant="danger" :disabled="!!busy || saving" @click="remove">删除账号</AppButton>
    </template>
  </AppModal>
</template>

<script setup lang="ts">
import { RouterLink } from 'vue-router'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import AppModal from '@/components/AppModal.vue'
import AppSelect from '@/components/AppSelect.vue'
import DeskState from '@/components/admin/DeskState.vue'
import Icon from '@/components/Icon.vue'
import StatusTag from '@/components/StatusTag.vue'
import ProviderBadge from '@/components/admin/ProviderBadge.vue'
import { proxyEndpoint } from '@/api/proxyTypes'
import type { Account } from '@/api/types'
import type { useAccountDetail } from '@/composables/useAccountDetail'
import { formatPhone } from '@/utils/format'
import { shortTime } from '@/utils/time'

const props = defineProps<{
  state: ReturnType<typeof useAccountDetail>
  providerNameOf?: (id: string | null | undefined) => string
}>()
const emit = defineEmits<{ 'open-password': [account: Account] }>()
// state 中的字段均为 ref/函数，解构后仍保持响应性，模板写法与原页面一致。
const {
  busy, showDetail, detailLoading, detailError, detailSaveError,
  detailActionResult, detailActionTone, detailId, detailEmail, detail,
  edit, saving, proxyOptions, selectedProxy, proxyLoading, proxyLoadError,
  proxySaving, proxySelect, proxyFeedback, proxyChanged, unavailableProxy,
  showRemove, removeTarget, STATUS_OPTIONS,
  openDetail, retryProxyOptions, saveProxy, saveEdit,
  sync, relogin, verify, confirmRemove, remove,
} = props.state
</script>

<style scoped>
.account-actions, .account-tags { display: flex; flex-wrap: wrap; align-items: center; gap: 3px 7px; min-width: 0; }
.account-tags, .form-hint, .detail-stats dt { font-size: var(--fs-12, 12px); }
.detail, .detail-summary, .detail-section { display: grid; gap: 12px; min-width: 0; overflow-wrap: anywhere; }
.detail-section { border-top: 1px solid var(--line); padding-top: 12px; }
.detail-section h4 { font-size: var(--fs-14, 14px); }
.detail-section h4 span { margin-left: 5px; }
.detail-stats { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); border-block: 1px solid var(--line); margin: 0; }
.detail-stats > div { padding: 8px 5px; }
.detail-stats > div + div { border-inline-start: 1px solid var(--line); padding-inline-start: 9px; }
.detail-stats dt { color: var(--ink-3); }
.detail-stats dd { margin: 0; }
.related-list li { display: flex; flex-wrap: wrap; align-items: center; gap: 5px 9px; padding-block: 7px; border-top: 1px solid var(--line); }
.related-link { color: var(--acc); text-decoration: underline; text-underline-offset: 3px; }

@media (pointer: coarse) { .account-actions .btn { min-height: 44px; } }
</style>

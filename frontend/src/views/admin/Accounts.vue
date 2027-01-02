<template>
  <div class="account-registry">
    <section class="account-sheet" aria-labelledby="account-registry-title" :aria-busy="loading">
      <header class="account-head">
        <div>
          <p class="eyebrow">ACCOUNT REGISTRY</p>
          <h2 id="account-registry-title" class="section-title">账号清单</h2>
        </div>
        <div class="account-actions">
          <AppButton size="sm" variant="outline" :loading="loading" @click="load()">
            <template #icon><Icon name="refresh" :size="15" /></template>刷新
          </AppButton>
          <AppButton size="sm" variant="primary" @click="forms.openAdd">
            <template #icon><Icon name="userPlus" :size="15" /></template>添加账号
          </AppButton>
        </div>
      </header>
      <div class="account-filters">
        <form class="search-form" role="search" @submit.prevent="applySearch">
          <AppInput v-model="q" icon="search" type="search" placeholder="搜索邮箱或备注" aria-label="搜索邮箱或备注" />
          <AppButton type="submit" size="sm" variant="outline">搜索</AppButton>
        </form>
        <DeskFilters :model-value="status" :options="ACCOUNT_STATUS_FILTERS" label="按账号状态筛选" @update:model-value="setStatus" />
        <ProviderFilter :model-value="provider" :providers="providerState.providers.value" @update:model-value="setProvider" />
      </div>
      <p v-if="!loading && !error" class="result-count faint" role="status">
        显示 <strong class="mono">{{ accounts.length }}</strong> / <strong class="mono">{{ total }}</strong> 个账号
        <template v-if="appliedQuery"> · 搜索「{{ appliedQuery }}」</template>
        <template v-if="provider"> · 上游 {{ providerState.nameOf(provider) }}</template>
        <template v-if="lastUpdated"> · 上次更新 <span class="mono">{{ clockTime(lastUpdated) }}</span></template>
        <template v-if="refreshing"> · 正在更新…</template>
      </p>
      <DeskState v-if="error" kind="error" title="无法读取账号池" :hint="error">
        <template #action><AppButton variant="outline" size="sm" @click="load()">重试</AppButton></template>
      </DeskState>
      <DeskState v-else-if="loading && !accounts.length" kind="loading" icon="clock" title="正在读取账号…" />
      <DeskState v-else-if="!accounts.length" :icon="status || provider || appliedQuery ? 'search' : 'users'" :title="status || provider || appliedQuery ? '没有匹配的账号' : '尚无账号'" :hint="status || provider || appliedQuery ? '可以清除筛选后重试。' : '点击清单上方的「添加账号」，选择上游插件后自动注册或手动添加。'">
        <template v-if="status || provider || appliedQuery" #action><AppButton variant="outline" size="sm" @click="clearFilters">清除筛选</AppButton></template>
      </DeskState>

      <template v-if="accounts.length">
        <div class="account-columns eyebrow" aria-hidden="true"><span>账号 / 状态</span><span>最近登录 / 保活</span><span>操作</span></div>
        <ul class="account-list" role="list">
          <AccountRow v-for="a in accounts" :key="a.id" :account="a" :busy="busy"
            :provider-name="providerState.nameOf(a.provider)" 
            @open="(account) => detailState.openDetail(account.id, account.email)"
            @sync="detailState.sync" @relogin="detailState.relogin"
            @continue="forms.openDialGuided" />
        </ul>
      </template>
    </section>

    <AccountDetailModal :state="detailState" :provider-name-of="providerState.nameOf" @open-password="forms.openPassword" />
    <AccountFormModals :state="forms" />
  </div>
</template>

<script setup lang="ts">
import { useMessage } from '@/feedback'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import DeskFilters from '@/components/admin/DeskFilters.vue'
import ProviderFilter from '@/components/admin/ProviderFilter.vue'
import DeskState from '@/components/admin/DeskState.vue'
import Icon from '@/components/Icon.vue'
import AccountDetailModal from '@/components/admin/accounts/AccountDetailModal.vue'
import AccountFormModals from '@/components/admin/accounts/AccountFormModals.vue'
import AccountRow from '@/components/admin/accounts/AccountRow.vue'
import { useAccountDetail } from '@/composables/useAccountDetail'
import { useAccountForms } from '@/composables/useAccountForms'
import { useAccountsList } from '@/composables/useAccountsList'
import { useProviders } from '@/composables/useProviders'
import { onMounted } from 'vue'
import { ACCOUNT_STATUS_FILTERS } from '@/utils/labels'
import { clockTime } from '@/utils/time'

const message = useMessage()
const {
  accounts, total, loading, error, status, provider, q, appliedQuery,
  lastUpdated, refreshing, load, applySearch, setStatus, setProvider, clearFilters,
} = useAccountsList()
const providerState = useProviders()
onMounted(() => { void providerState.load() })
const detailState = useAccountDetail({ load, message })
const { busy } = detailState
const forms = useAccountForms({ load, message, providerState })
</script>

<style scoped>
.account-registry { min-width: 0; container-type: inline-size; }
.account-sheet {
  --account-pad: clamp(14px, 2vw, 24px);
  --account-columns: minmax(0, 1.75fr) minmax(0, 1.2fr) minmax(0, 1.28fr);
  background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-lg, 12px); min-width: 0;
}
.account-head, .account-filters { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 4px 16px; border-bottom: 1px solid var(--line); padding-inline: var(--account-pad); }
.account-head { padding-block: 11px; }
.account-head h2 { margin-top: 3px; }
.account-filters { padding-top: 6px; }
.search-form { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: 6px; flex: 0 1 300px; min-width: 0; }
.account-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 3px 7px; min-width: 0; }
.result-count { padding: 8px var(--account-pad); overflow-wrap: anywhere; font-size: var(--fs-12, 12px); }
.account-columns {
  display: grid; grid-template-columns: var(--account-columns); gap: 5px 12px;
  padding-inline: var(--account-pad); min-width: 0;
  padding-block: 8px; background: var(--bg); border-block: 1px solid var(--line);
}

@container (max-width: 820px) {
  .account-sheet { --account-columns: minmax(0, 1.45fr) minmax(0, 1fr); }
  .account-columns > :last-child { display: none; }
}
@container (max-width: 560px) {
  .account-columns { display: none; }
  .account-sheet { --account-columns: minmax(0, 1fr); }
  .account-list { border-top: 1px solid var(--line); }
  .search-form { flex: 1 0 100%; }
}
@media (pointer: coarse) { .account-actions .btn { min-height: 44px; } }
</style>

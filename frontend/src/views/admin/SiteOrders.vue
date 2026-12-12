<template>
  <div class="sd-page site-order-desk">
    <!-- @vue-generic {import('@/api/siteTypes').SiteOrder} -->
    <DeskList label="站点兑换订单" path="/admin/site-orders" :params="filters">
      <template #toolbar="{ busy, reload }">
        <header class="sd-toolbar">
          <div>
            <p class="eyebrow accent">SITE REDEMPTION LEDGER</p>
            <h2 class="section-title">站点兑换流水</h2>
            <p class="sd-note">记录站点用户用码兑换的号码，与上游支付订单分开。号码和兑换码均保持脱敏。</p>
          </div>
          <AppButton size="sm" variant="outline" :loading="busy" @click="reload">
            <template #icon><Icon name="refresh" :size="15" /></template>刷新记录
          </AppButton>
        </header>
        <form class="order-search" @submit.prevent="applySearch(reload)">
          <div class="field search-field">
            <label for="site-orders-search" class="field-label">用户名或兑换码片段</label>
            <AppInput v-model="draft" input-id="site-orders-search" type="search" icon="search"
              described-by="site-orders-search-hint" placeholder="例如用户名，或 ABCD******WXYZ" :maxlength="64" @paste="maskPaste" />
          </div>
          <div class="sd-actions search-actions">
            <AppButton type="submit" variant="primary">搜索</AppButton>
            <AppButton v-if="draft || query" variant="ghost" @click="clearSearch">清除</AppButton>
          </div>
          <p id="site-orders-search-hint" class="sd-note">可搜索前四位、后四位或列表中的脱敏值。粘贴完整兑换码时，会先脱敏再查找。</p>
        </form>
      </template>
      <template #default="{ items }"><RedemptionLedger :items="items" admin /></template>
      <template #empty>
        <EmptyState :title="query ? '没有匹配的兑换订单' : '尚无站点兑换订单'" :icon="query ? 'search' : 'receipt'"
          :hint="query ? '检查用户名或兑换码片段，或清除搜索查看全部。' : '用户成功兑换号码后，这里会出现兑换流水。'">
          <template v-if="query" #action><AppButton variant="outline" size="sm" @click="clearSearch">查看全部</AppButton></template>
        </EmptyState>
      </template>
    </DeskList>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import EmptyState from '@/components/EmptyState.vue'
import Icon from '@/components/Icon.vue'
import DeskList from '@/components/siteDesk/DeskList.vue'
import RedemptionLedger from '@/components/siteDesk/RedemptionLedger.vue'

const draft = ref('')
const query = ref('')
// Never send a full redeem secret in a GET URL. Match the server's displayed mask.
const filters = computed(() => ({ q: query.value || undefined }))
function maskVoucher(value: string) {
  const normalized = value.trim().replace(/[-\s]/g, '').toUpperCase()
  return /^[A-Z2-7]{20}$/.test(normalized) ? `${normalized.slice(0, 4)}******${normalized.slice(-4)}` : value
}
function maskPaste(event: ClipboardEvent) {
  const text = event.clipboardData?.getData('text/plain') ?? ''
  const masked = maskVoucher(text)
  if (masked !== text) { event.preventDefault(); draft.value = masked }
}
function applySearch(reload: () => void) {
  const text = maskVoucher(draft.value).trim()
  draft.value = text
  if (query.value === text) reload()
  else query.value = text
}
function clearSearch() {
  draft.value = ''
  query.value = ''
  document.getElementById('site-orders-search')?.focus()
}
</script>

<style scoped>
.site-order-desk h2 { margin: 3px 0 5px; }
.order-search {
  display: flex; flex-wrap: wrap; align-items: end; gap: 8px 10px;
  padding-block: var(--sp-3); border-block: 1px solid var(--line);
}
.search-field { flex: 1 1 240px; max-width: 400px; }
.order-search > p { flex-basis: 100%; }
@media (max-width: 460px) {
  .search-field { flex-basis: 100%; }
  .search-actions { width: 100%; }
}
</style>

<template>
  <div class="settings-sheet">
    <DeskSettingsSection section-id="settings-providers" index="09 / PROVIDERS" title="上游插件"
      description="每个上游是一个内置插件。启停立即生效，不随上方设置一并保存；停用后不能新增账号、选号或下单，已有账号的登录、保活、短信与支付确认不受影响。">
      <DeskState v-if="providerState.loading.value && !providerState.providers.value.length"
        kind="loading" icon="clock" title="正在读取上游插件…" />
      <DeskState v-else-if="providerState.error.value && !providerState.providers.value.length"
        kind="error" title="无法读取上游插件" :hint="providerState.error.value">
        <template #action>
          <AppButton size="sm" variant="outline" @click="providerState.load(true)">重试</AppButton>
        </template>
      </DeskState>
      <DeskState v-else-if="!providerState.providers.value.length" icon="server"
        title="尚无上游插件" hint="后端未注册任何上游插件。" />
      <ul v-else class="provider-list" role="list">
        <li v-for="provider in providerState.providers.value" :key="provider.id" class="provider-row">
          <div class="provider-main">
            <p class="provider-title">
              <strong>{{ provider.name }}</strong>
              <span class="pill" :class="provider.enabled ? 'ok' : 'mute'">
                <span class="dot" />{{ provider.enabled ? '已启用' : '已停用' }}
              </span>
              <span class="faint mono">{{ provider.id }} · v{{ provider.version }}</span>
              <span v-if="(provider.cooldown_remaining ?? 0) > 0" class="pill warn">
                限流冷却 {{ provider.cooldown_remaining }}s
              </span>
            </p>
            <p v-if="provider.description" class="faint provider-desc">{{ provider.description }}</p>
            <p class="provider-meta">
              <span v-for="country in providerCountries(provider)" :key="country.code" class="chip">
                {{ country.name }} <span class="mono">{{ country.code }}</span>
                <template v-if="country.assignment === 'random'">· 随机分配</template>
              </span>
              <span v-for="label in capabilityLabels(provider)" :key="label" class="capability">{{ label }}</span>
            </p>
            <p class="provider-meta faint">
              <span>账号 <strong class="mono">{{ provider.accounts_count }}</strong></span>
              <span>号码 <strong class="mono">{{ provider.numbers_count }}</strong></span>
              <span>订单 <strong class="mono">{{ provider.orders_count }}</strong></span>
              <span>{{ providerModes(provider).map((mode) => MODE_LABELS[mode]).join(' / ') || '不支持添加账号' }}</span>
            </p>
          </div>
          <div class="provider-toggle">
            <AppSwitch :model-value="provider.enabled" :disabled="toggling === provider.id"
              :ariaLabel="`${provider.enabled ? '停用' : '启用'}上游插件 ${provider.name}`"
              @update:model-value="(value) => toggle(provider, value)" />
            <span class="faint">{{ toggling === provider.id ? '处理中…' : provider.enabled ? '启用中' : '已停用' }}</span>
            <AppButton v-if="(provider.cooldown_remaining ?? 0) > 0" size="sm" variant="outline"
              :disabled="clearing === provider.id" @click="clearCooldown(provider)">清除冷却</AppButton>
          </div>
        </li>
      </ul>
      <p v-if="toggleError" class="notice bad" role="alert">{{ toggleError }}</p>
    </DeskSettingsSection>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { confirmDialog, useMessage } from '@/feedback'
import AppButton from '@/components/AppButton.vue'
import AppSwitch from '@/components/AppSwitch.vue'
import DeskSettingsSection from '@/components/admin/DeskSettingsSection.vue'
import DeskState from '@/components/admin/DeskState.vue'
import { apiPatch, apiPost, ApiError } from '@/api/client'
import type { Provider } from '@/api/types'
import { useProviders } from '@/composables/useProviders'
import {
  MODE_LABELS, capabilityLabels, providerCountries, providerModes,
} from '@/utils/providers'

const message = useMessage()
const providerState = useProviders()
const toggling = ref<string | null>(null)
const toggleError = ref('')
const clearing = ref<string | null>(null)

onMounted(() => { void providerState.load() })

async function clearCooldown(provider: Provider) {
  clearing.value = provider.id
  try {
    const updated = await apiPost<Provider>(
      `/admin/providers/${encodeURIComponent(provider.id)}/clear-cooldown`)
    providerState.upsert(updated)
    message.success(`已清除 ${provider.name} 的限流冷却`)
  } catch (err) {
    toggleError.value = err instanceof ApiError ? err.message : '清除冷却失败'
  } finally {
    clearing.value = null
  }
}

async function toggle(provider: Provider, enabled: boolean) {
  if (toggling.value) return
  if (!enabled) {
    const confirmed = await confirmDialog({
      title: `停用上游插件 ${provider.name}？`,
      content: '停用后不能新增账号、自动注册、选号或下单/续费；已有账号的登录、保活、短信轮询、支付确认与同步不受影响，可随时重新启用。',
      positiveText: '停用插件',
      negativeText: '保持启用',
    })
    if (!confirmed) return
  }
  toggling.value = provider.id
  toggleError.value = ''
  try {
    const updated = await apiPatch<Provider>(
      `/admin/providers/${encodeURIComponent(provider.id)}`, { enabled })
    providerState.upsert(updated)
    message.success(enabled ? `已启用上游插件 ${provider.name}` : `已停用上游插件 ${provider.name}`)
  } catch (err) {
    toggleError.value = err instanceof ApiError ? err.message : '修改插件状态失败'
  } finally {
    toggling.value = null
  }
}
</script>

<style scoped>
.provider-list { display: grid; margin: 0; padding: 0; list-style: none; }
.provider-row {
  display: flex; flex-wrap: wrap; align-items: flex-start; justify-content: space-between;
  gap: 8px 16px; padding-block: 12px; min-width: 0; overflow-wrap: anywhere;
}
.provider-row + .provider-row { border-top: 1px solid var(--line); }
.provider-main { display: grid; gap: 6px; flex: 1 1 280px; min-width: 0; }
.provider-title { display: flex; flex-wrap: wrap; align-items: center; gap: 5px 9px; margin: 0; }
.provider-desc { margin: 0; font-size: var(--fs-13, 13px); }
.provider-meta {
  display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; margin: 0;
  font-size: var(--fs-12, 12px);
}
.capability { padding: 1px 7px; border-radius: var(--r-full); background: var(--muted-surface); color: var(--ink-2); }
.provider-toggle { display: flex; align-items: center; gap: 7px; flex: none; font-size: var(--fs-12, 12px); }
</style>

<template>
  <AppModal :model-value="showAdd" title="添加账号" :subtitle="stepSubtitle" wide
    :close-on-backdrop="!busy"
    @update:model-value="(value) => { if (!busy) showAdd = value }">
    <ol class="add-steps" aria-label="添加账号步骤">
      <li v-for="(label, index) in STEP_LABELS" :key="label"
        :class="{ current: stepIndex === index, done: stepIndex > index }"
        :aria-current="stepIndex === index ? 'step' : undefined">
        <span class="mono">{{ index + 1 }}</span>{{ label }}
      </li>
    </ol>

    <!-- 第一步：选上游插件 -->
    <div v-if="addStep === 'provider'" class="add-pane">
      <DeskState v-if="providerState.loading.value && !providerState.providers.value.length"
        kind="loading" icon="clock" title="正在读取上游插件…" />
      <DeskState v-else-if="providerState.error.value && !providerState.providers.value.length"
        kind="error" title="无法读取上游插件" :hint="providerState.error.value">
        <template #action>
          <AppButton size="sm" variant="outline" @click="providerState.load(true)">重试</AppButton>
        </template>
      </DeskState>
      <DeskState v-else-if="!providerState.providers.value.length" icon="server"
        title="尚无上游插件" hint="后端未注册任何上游插件，无法添加账号。" />
      <div v-else class="provider-cards">
        <button v-for="provider in providerState.providers.value" :key="provider.id" type="button"
          class="provider-card" :class="{ disabled: !provider.enabled, selected: provider.id === selectedProviderId }"
          :disabled="!provider.enabled"
          :aria-label="provider.enabled ? `选择上游 ${provider.name}` : `上游 ${provider.name} 已停用，不可选择`"
          @click="chooseProvider(provider)">
          <span class="provider-card-head">
            <strong>{{ provider.name }}</strong>
            <span class="pill" :class="provider.enabled ? 'ok' : 'mute'">
              <span class="dot" />{{ provider.enabled ? '已启用' : '已停用' }}
            </span>
            <span class="faint mono">v{{ provider.version }}</span>
          </span>
          <span v-if="provider.description" class="provider-desc">{{ provider.description }}</span>
          <span class="provider-meta">
            <span v-for="country in providerCountries(provider)" :key="country.code" class="chip">
              {{ country.name }} <span class="mono">{{ country.code }}</span>
              <template v-if="country.assignment === 'random'">· 随机分配</template>
            </span>
            <span v-if="!providerCountries(provider).length" class="chip">未声明国家</span>
          </span>
          <span class="provider-meta faint">
            <span v-for="label in capabilityLabels(provider)" :key="label" class="capability">{{ label }}</span>
          </span>
          <span class="provider-meta faint">
            <span>账号 {{ provider.accounts_count }}</span>
            <span>号码 {{ provider.numbers_count }}</span>
            <span>订单 {{ provider.orders_count }}</span>
            <span>{{ providerModes(provider).map((mode) => MODE_LABELS[mode]).join(' / ') || '不支持添加账号' }}</span>
          </span>
          <span v-if="!provider.enabled" class="provider-disabled-note">
            已停用：不能新增账号，可在设置页「上游插件」重新启用；已有账号的登录、保活与短信不受影响。
          </span>
        </button>
      </div>
      <div class="form-actions">
        <AppButton variant="ghost" @click="showAdd = false">取消</AppButton>
      </div>
    </div>

    <!-- 第二步：选添加方式 -->
    <div v-else-if="addStep === 'mode'" class="add-pane">
      <p class="selection-summary">
        上游：<strong>{{ selectedProvider?.name }}</strong>
        <span v-if="selectedProvider?.description" class="faint"> · {{ selectedProvider.description }}</span>
      </p>
      <DeskState v-if="!availableModes.length" icon="alert" title="该插件不支持添加账号"
        hint="插件未声明自动注册或手动添加模式，请返回选择其他上游。" />
      <div v-else class="mode-cards">
        <button v-for="mode in availableModes" :key="mode" type="button" class="mode-card"
          :class="{ selected: addMode === mode }" @click="chooseMode(mode)">
          <strong>{{ isDial && mode === 'manual' ? '手动填写 API Key' : MODE_LABELS[mode] }}</strong>
          <span class="faint">{{ isDial && mode === 'manual'
            ? '已有 Dial 账号时填邮箱 + sk_live_ API Key，校验后自动同步领取号码与余额，无需选号。'
            : MODE_HINTS[mode] }}</span>
        </button>
        <button v-if="isDial" type="button" class="mode-card" @click="chooseGuided">
          <strong>引导注册新账号</strong>
          <span class="faint">邮箱验证码 → 绑定手机号 → 短信验证码，逐步开通；可中断，pending 账号稍后继续。注册暂停时需 coupon。</span>
        </button>
      </div>
      <p v-if="availableModes.length === 1 && !isDial" class="faint form-hint">
        该插件仅支持{{ MODE_LABELS[availableModes[0]] }}。
      </p>
      <div class="form-actions">
        <AppButton variant="ghost" @click="backStep">
          <template #icon><Icon name="arrowLeft" :size="15" /></template>返回选上游
        </AppButton>
        <AppButton variant="ghost" @click="showAdd = false">取消</AppButton>
      </div>
    </div>

    <!-- 第三步（Dial）：引导注册向导 -->
    <div v-else-if="addStep === 'guided'" class="add-pane">
      <p class="selection-summary"><strong>Dial</strong> · 引导注册</p>
      <DialGuidedWizard :state="guided" @back="backStep" @close="showAdd = false" />
    </div>

    <!-- 第三步：按声明动态渲染表单 + 代理三选一 -->
    <form v-else class="account-form" @submit.prevent="submitAdd">
      <p class="selection-summary">
        <strong>{{ selectedProvider?.name }}</strong> · {{ addMode ? MODE_LABELS[addMode] : '' }}
      </p>
      <div v-if="addMode === 'auto'" class="form-field count-field">
        <span>数量（1–5 个）</span>
        <AppNumber v-model="addCount" :min="1" :max="5" ariaLabel="注册数量" :disabled="submitting" />
      </div>
      <div v-for="field in descriptors" :key="field.name" class="form-field">
        <span>{{ field.label }}<template v-if="field.required"> *</template><template v-else>（选填）</template></span>
        <AppSelect v-if="field.control === 'select'"
          :model-value="fieldValues[field.name] ?? ''"
          :options="selectOptions(field)" :ariaLabel="field.label" :disabled="submitting"
          @update:model-value="(value) => setFieldValue(field.name, value)" />
        <textarea v-else-if="field.control === 'textarea'" class="form-textarea"
          :value="fieldValues[field.name] ?? ''" :placeholder="field.placeholder"
          :aria-label="field.label" :disabled="submitting" rows="3"
          @input="setFieldValue(field.name, ($event.target as HTMLTextAreaElement).value)" />
        <AppInput v-else :model-value="fieldValues[field.name] ?? ''"
          :type="field.control" :placeholder="field.placeholder" :ariaLabel="field.label"
          :autocomplete="field.autocomplete" :mono="field.control === 'email'"
          :disabled="submitting"
          @update:model-value="(value) => setFieldValue(field.name, value)" />
        <p v-if="field.help" class="faint form-hint">{{ field.help }}</p>
      </div>
      <p v-if="!descriptors.length" class="faint form-hint">该插件未声明额外字段，确认代理方式后即可提交。</p>

      <fieldset class="proxy-field" :disabled="submitting">
        <legend>代理方式</legend>
        <div class="proxy-modes" role="radiogroup" aria-label="代理方式">
          <label v-for="option in PROXY_MODE_OPTIONS" :key="option.value" class="proxy-mode"
            :class="{ selected: proxyMode === option.value }">
            <input v-model="proxyMode" type="radio" name="add-account-proxy-mode" :value="option.value" />
            <span><strong>{{ option.label }}</strong><span class="faint">{{ option.hint }}</span></span>
          </label>
        </div>
        <div v-if="proxyMode === 'specified'" class="form-field proxy-select">
          <label for="add-account-proxy">指定代理</label>
          <select id="add-account-proxy" v-model="proxyId" class="form-select"
            :disabled="submitting || formProxyLoading">
            <option value="">请选择代理</option>
            <option v-for="proxy in formProxyChoices(proxyId)" :key="proxy.id" :value="String(proxy.id)">
              {{ proxy.name }} · #{{ proxy.id }} · {{ proxyEndpoint(proxy) }}
            </option>
          </select>
          <p class="faint form-hint">{{ formProxyHint }}</p>
          <p v-if="!formProxyLoading && !formProxyChoices(proxyId).length" class="faint form-hint">
            代理池暂无启用代理，可先到代理页添加，或改选其他代理方式。
          </p>
        </div>
      </fieldset>

      <div v-if="addMode === 'manual'" class="form-switch">
        <AppSwitch v-model="addTryLogin" ariaLabel="添加后尝试登录" :disabled="submitting" />
        <div>
          <strong>添加后尝试登录</strong>
          <p class="faint form-hint">登录成功后，后台会同步该账号的已购号码。</p>
        </div>
      </div>
      <p v-if="isDial" class="faint form-hint">
        还没有 Dial 账号？
        <button type="button" class="guided-link" :disabled="submitting" @click="chooseGuided">改用引导注册</button>
        （邮箱验证码 + 绑定手机号逐步开通）
      </p>
      <p v-if="addError" class="notice bad" role="alert">{{ addError }}</p>
      <div class="form-actions">
        <AppButton variant="ghost" :disabled="submitting" @click="backStep">
          <template #icon><Icon name="arrowLeft" :size="15" /></template>上一步
        </AppButton>
        <AppButton variant="ghost" :disabled="submitting" @click="showAdd = false">取消</AppButton>
        <AppButton type="submit" variant="primary" :loading="submitting">
          {{ addMode === 'auto' ? '开始注册' : '添加账号' }}
        </AppButton>
      </div>
    </form>
  </AppModal>
</template>

<script setup lang="ts">
import { computed, defineAsyncComponent } from 'vue'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import AppModal from '@/components/AppModal.vue'
import AppNumber from '@/components/AppNumber.vue'
import AppSelect from '@/components/AppSelect.vue'
import AppSwitch from '@/components/AppSwitch.vue'
import DeskState from '@/components/admin/DeskState.vue'
// 懒加载：向导只在选 Dial 引导注册时需要，避免撑大账号页 chunk。
const DialGuidedWizard = defineAsyncComponent(() => import('./DialGuidedWizard.vue'))
import Icon from '@/components/Icon.vue'
import { proxyEndpoint } from '@/api/proxyTypes'
import type { useAccountForms } from '@/composables/useAccountForms'
import {
  MODE_HINTS, MODE_LABELS, PROXY_MODE_OPTIONS, capabilityLabels,
  providerCountries, providerModes, type FieldDescriptor,
} from '@/utils/providers'

const props = defineProps<{ state: ReturnType<typeof useAccountForms> }>()
const {
  showAdd, addStep, selectedProviderId, selectedProvider, availableModes,
  addMode, descriptors, fieldValues, setFieldValue,
  addCount, addTryLogin, proxyMode, proxyId,
  submitting, addError, chooseProvider, chooseMode, backStep, submitAdd,
  guided, chooseGuided,
  providerState, formProxyLoading, formProxyHint, formProxyChoices,
} = props.state

const STEP_LABELS = ['选上游插件', '选添加方式', '填写信息'] as const
const stepIndex = computed(() => addStep.value === 'provider' ? 0 : addStep.value === 'mode' ? 1 : 2)
const isDial = computed(() => selectedProviderId.value === 'dial')
const busy = computed(() => submitting.value || guided.submitting.value)
const stepSubtitle = computed(() => [
  '先选择账号所属的上游插件。',
  '再选择自动注册或手动添加（按插件声明）。',
  '表单按插件声明生成，代理方式三选一。',
][stepIndex.value])

function selectOptions(field: FieldDescriptor) {
  return field.required ? field.options : [{ value: '', label: '未选择' }, ...field.options]
}
</script>

<style scoped>
.add-steps {
  display: flex; flex-wrap: wrap; gap: 4px 18px; margin: 0 0 14px; padding: 0; list-style: none;
  color: var(--ink-3); font-size: var(--fs-13, 13px);
}
.add-steps li { display: inline-flex; align-items: center; gap: 6px; min-height: 32px; }
.add-steps li span {
  display: inline-grid; place-items: center; width: 22px; height: 22px; border-radius: 50%;
  border: 1px solid var(--line-strong); font-size: var(--fs-11, 11px);
}
.add-steps li.current { color: var(--acc); font-weight: 700; }
.add-steps li.current span { border-color: var(--acc); background: var(--acc-soft); }
.add-steps li.done { color: var(--ink-2); }
.add-pane, .account-form { display: grid; gap: 12px; min-width: 0; overflow-wrap: anywhere; }
.provider-cards, .mode-cards { display: grid; gap: 10px; }
.provider-card, .mode-card {
  display: grid; gap: 7px; width: 100%; min-width: 0; padding: 13px 15px; text-align: start;
  border: 1px solid var(--control-line); border-radius: var(--r-md, 10px);
  background: var(--surface); color: var(--ink-1); font: inherit; cursor: pointer;
}
.provider-card:hover:not(:disabled), .mode-card:hover { border-color: var(--acc); }
.provider-card.selected, .mode-card.selected {
  border-color: var(--acc); background: var(--acc-soft-2, var(--acc-soft));
  box-shadow: inset 3px 0 var(--acc);
}
.provider-card.disabled { opacity: .62; cursor: not-allowed; }
.provider-card-head { display: flex; flex-wrap: wrap; align-items: center; gap: 5px 9px; }
.provider-desc { color: var(--ink-2); font-size: var(--fs-13, 13px); }
.provider-meta { display: flex; flex-wrap: wrap; gap: 4px 10px; align-items: center; font-size: var(--fs-12, 12px); }
.capability { padding: 1px 7px; border-radius: var(--r-full); background: var(--muted-surface); }
.provider-disabled-note { color: var(--warn); font-size: var(--fs-12, 12px); }
.mode-card strong { font-size: var(--fs-15, 15px); }
.guided-link {
  border: 0; padding: 4px 2px; background: none; color: var(--acc);
  font: inherit; font-weight: 700; cursor: pointer; text-decoration: underline;
  text-underline-offset: 3px; min-height: 32px;
}
.guided-link:disabled { opacity: .55; cursor: not-allowed; }
.mode-card .faint { font-size: var(--fs-13, 13px); }
.selection-summary { margin: 0; }
.form-hint { font-size: var(--fs-12, 12px); }
.count-field { max-width: 220px; }
.form-textarea {
  width: 100%; min-width: 0; padding: 9px 11px; resize: vertical;
  border: 1px solid var(--control-line); border-radius: var(--r-sm);
  background: var(--surface); color: var(--ink-1); font-size: var(--fs-13, 13px);
}
.form-textarea:focus-visible { outline: none; border-color: var(--acc); box-shadow: var(--sh-focus); }
.proxy-field { display: grid; gap: 10px; min-inline-size: 0; margin: 0; padding: 12px 0 0; border: 0; border-top: 1px solid var(--line); }
.proxy-field legend { padding: 0; float: left; width: 100%; margin-bottom: 8px; color: var(--ink-2); font-weight: 650; font-size: var(--fs-13, 13px); }
.proxy-modes { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; clear: both; }
.proxy-mode {
  display: flex; align-items: flex-start; gap: 8px; min-height: 48px; padding: 10px 12px;
  border: 1px solid var(--control-line); border-radius: var(--r-md, 10px); cursor: pointer;
}
.proxy-mode.selected { border-color: var(--acc); background: var(--acc-soft); }
.proxy-mode input { width: 18px; height: 18px; margin-top: 2px; flex: none; accent-color: var(--acc); }
.proxy-mode > span { display: grid; gap: 2px; min-width: 0; }
.proxy-mode .faint { font-size: var(--fs-12, 12px); }
.proxy-select { margin-top: 2px; }
.form-switch { display: flex; flex-wrap: wrap; align-items: flex-start; gap: 5px 9px; padding-block: 7px; border-top: 1px solid var(--line); }
.form-switch > div { flex: 1 1 14ch; }
@media (max-width: 640px) { .proxy-modes { grid-template-columns: minmax(0, 1fr); } }
@media (pointer: coarse) { .form-actions .btn, .provider-card, .mode-card { min-height: 44px; } }
</style>

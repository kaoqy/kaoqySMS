<template>
  <div class="inp" :class="{ 'is-sm': size === 'sm', 'is-mono': mono, 'is-disabled': disabled, 'is-invalid': invalid }">
    <Icon v-if="icon" :name="icon" :size="17" class="inp-ico" />
    <slot name="prefix" />
    <input :id="inputId" :name="name" :value="modelValue" :type="inputType" :placeholder="placeholder"
      :disabled="disabled" :autofocus="autofocus" :maxlength="maxlength" :inputmode="inputmode"
      :aria-label="ariaLabel || ($attrs['aria-label'] as string | undefined) || (inputId ? undefined : placeholder)"
      :aria-describedby="describedBy" :aria-invalid="invalid || undefined" :autocomplete="autocomplete" :required="required" spellcheck="false"
      @input="onInput" @keyup.enter="emit('enter')" />
    <button v-if="clearable && modelValue && !disabled" type="button" class="btn btn-ghost btn-icon clear"
      aria-label="清除输入" @click="clear">
      <Icon name="x" :size="15" />
    </button>
    <slot name="suffix" />
    <button v-if="type === 'password'" type="button" class="btn btn-ghost btn-icon reveal" :disabled="disabled"
      :aria-label="revealed ? '隐藏密码' : '显示密码'" :aria-pressed="revealed" @click="revealed = !revealed">
      <Icon :name="revealed ? 'eyeOff' : 'eye'" :size="17" />
    </button>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import Icon from './Icon.vue'
import type { IconName } from './icons'

const props = withDefaults(defineProps<{
  modelValue: string; placeholder?: string; type?: 'text' | 'password' | 'email' | 'search';
  icon?: IconName; mono?: boolean; size?: 'sm' | 'md'; disabled?: boolean; autofocus?: boolean;
  maxlength?: number; inputmode?: 'text' | 'numeric' | 'decimal' | 'email'; ariaLabel?: string;
  inputId?: string; name?: string; autocomplete?: string; describedBy?: string; required?: boolean;
  clearable?: boolean; invalid?: boolean;
}>(), { type: 'text', size: 'md', autocomplete: 'off' })
const emit = defineEmits<{ (e: 'update:modelValue', v: string): void; (e: 'enter'): void }>()
const revealed = ref(false)
const clearable = computed(() => props.clearable ?? props.type === 'search')
const inputType = computed(() => props.type === 'password' && revealed.value ? 'text' : props.type)
function onInput(e: Event) { emit('update:modelValue', (e.target as HTMLInputElement).value) }
function clear() { emit('update:modelValue', '') }
</script>

<style scoped>
.inp {
  display: flex; align-items: center; min-width: 0; min-height: var(--control-h); gap: 8px; padding: 0 11px;
  background: var(--surface); color: var(--ink-1); border: 1px solid var(--control-line); border-radius: var(--r-sm);
  transition: border-color var(--t), background var(--t);
}
.inp.is-sm { min-height: 40px; padding-inline: 9px; }
.inp.is-sm input { min-height: 38px; }
.inp:hover { border-color: var(--acc); }
.inp:focus-within { border-color: var(--acc); box-shadow: var(--sh-focus); }
.inp.is-disabled { opacity: .58; }
.inp-ico { color: var(--ink-3); }
input { flex: 1; width: 100%; min-width: 0; min-height: 42px; padding: 0; background: transparent; border: 0; border-radius: 0; color: inherit; font-size: var(--fs-13); }
input:focus-visible { outline: none; } /* The whole control takes focus above. */
input::placeholder { color: var(--ink-3); }
.is-mono input { font-family: var(--font-mono); font-variant-numeric: tabular-nums; }
.reveal, .clear { margin-right: -9px; }
.inp.is-invalid { border-color: var(--bad); }
.inp.is-invalid:focus-within { box-shadow: 0 0 0 2px var(--bad); }
/* 隐藏浏览器自带 search 清除钮，避免与自研按钮重复 */
input[type='search']::-webkit-search-cancel-button { display: none; }
@media (pointer: coarse) {
  input { font-size: max(16px, var(--fs-13)); }
  .inp.is-sm { min-height: 44px; }
  .inp.is-sm input { min-height: 42px; }
}
</style>

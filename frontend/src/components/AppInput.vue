<template>
  <label class="inp" :class="[size === 'sm' ? 'is-sm' : '', { 'is-mono': mono, 'is-disabled': disabled }]">
    <Icon v-if="icon" :name="icon" :size="15" class="inp-ico" />
    <slot name="prefix" />
    <input
      :value="modelValue"
      :type="inputType"
      :placeholder="placeholder"
      :disabled="disabled"
      :autofocus="autofocus"
      :maxlength="maxlength"
      :inputmode="inputmode"
      :aria-label="ariaLabel || placeholder"
      autocomplete="off"
      spellcheck="false"
      @input="onInput"
      @keyup.enter="emit('enter')"
    />
    <slot name="suffix" />
    <button
      v-if="type === 'password'"
      type="button"
      class="reveal"
      :aria-label="revealed ? '隐藏密码' : '显示密码'"
      :aria-pressed="revealed ? 'true' : 'false'"
      @click="revealed = !revealed"
    >
      <Icon :name="revealed ? 'eyeOff' : 'eye'" :size="15" />
    </button>
  </label>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import Icon from './Icon.vue'
import type { IconName } from './icons'

const props = withDefaults(
  defineProps<{
    modelValue: string
    placeholder?: string
    type?: 'text' | 'password' | 'email' | 'search'
    icon?: IconName
    mono?: boolean
    size?: 'sm' | 'md'
    disabled?: boolean
    autofocus?: boolean
    maxlength?: number
    inputmode?: 'text' | 'numeric' | 'decimal' | 'email'
    ariaLabel?: string
  }>(),
  { type: 'text', size: 'md' },
)

const emit = defineEmits<{ (e: 'update:modelValue', v: string): void; (e: 'enter'): void }>()

const revealed = ref(false)
const inputType = computed(() => {
  if (props.type === 'password') return revealed.value ? 'text' : 'password'
  return props.type
})

function onInput(e: Event) {
  const el = e.target as HTMLInputElement
  emit('update:modelValue', el.value)
}
</script>

<style scoped>
.inp {
  display: flex;
  align-items: center;
  gap: 8px;
  height: 38px;
  padding: 0 12px;
  background: var(--panel-2);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  transition: border-color var(--t), box-shadow var(--t), background var(--t);
  min-width: 0;
}

.inp.is-sm {
  height: 32px;
  padding: 0 10px;
  border-radius: var(--r-xs);
}

.inp:focus-within {
  border-color: rgba(99, 102, 241, 0.6);
  box-shadow: 0 0 0 3px var(--brand-soft);
  background: var(--panel-solid);
}

.inp.is-disabled {
  opacity: 0.55;
}

.inp-ico {
  color: var(--text-faint);
}

.inp input {
  flex: 1;
  min-width: 0;
  height: 100%;
  background: transparent;
  border: 0;
  outline: 0;
  color: var(--text);
  font: inherit;
  font-size: 13.5px;
  letter-spacing: inherit;
}

.inp.is-sm input {
  font-size: 12.5px;
}

.inp.is-mono input {
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
  letter-spacing: 0.02em;
}

.inp input::placeholder {
  color: var(--text-faint);
}

.reveal {
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--text-faint);
  cursor: pointer;
  transition: color var(--t), background var(--t);
}

.reveal:hover {
  color: var(--text);
  background: var(--panel-2);
}
</style>

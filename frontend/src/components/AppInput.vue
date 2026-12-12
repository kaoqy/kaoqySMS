<template>
  <label
    class="inp"
    :class="[size === 'sm' ? 'is-sm' : '', { 'is-mono': mono, 'is-disabled': disabled }]"
  >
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
  background: var(--glass-bg-2);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  transition:
    border-color var(--t),
    box-shadow var(--t),
    background var(--t);
  min-width: 0;
}

.inp.is-sm {
  height: 32px;
  padding: 0 10px;
  border-radius: var(--r-xs);
}

.inp:hover {
  border-color: var(--line-strong);
}

.inp:focus-within {
  border-color: var(--acc-line);
  box-shadow: var(--sh-focus);
  background: var(--glass-bg);
}

.inp.is-disabled {
  opacity: 0.55;
}

.inp-ico {
  color: var(--ink-3);
}

.inp input {
  flex: 1;
  min-width: 0;
  height: 100%;
  background: transparent;
  border: 0;
  outline: 0;
  color: var(--ink-1);
  font: inherit;
  font-size: var(--fs-13);
  letter-spacing: inherit;
}

.inp input:focus-visible {
  outline: none;
}

.inp.is-sm input {
  font-size: var(--fs-12);
}

.inp.is-mono input {
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
  letter-spacing: 0.02em;
}

.inp input::placeholder {
  color: var(--ink-3);
}

.reveal {
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
  flex: none;
  border: 0;
  border-radius: var(--r-xs);
  background: transparent;
  color: var(--ink-3);
  cursor: pointer;
  transition:
    color var(--t),
    background var(--t);
}

.reveal:hover {
  color: var(--acc);
  background: var(--acc-soft-2);
}
</style>

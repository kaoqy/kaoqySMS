<template>
  <label class="num" :class="{ 'is-sm': size === 'sm' }">
    <input
      :value="text"
      type="number"
      :min="min"
      :max="max"
      :step="step"
      :placeholder="placeholder"
      :disabled="disabled"
      :aria-label="ariaLabel || placeholder"
      inputmode="numeric"
      @input="onInput"
      @blur="onBlur"
    />
    <span v-if="suffix" class="suffix">{{ suffix }}</span>
  </label>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'

const props = withDefaults(
  defineProps<{
    modelValue: number
    min?: number
    max?: number
    step?: number
    suffix?: string
    placeholder?: string
    size?: 'sm' | 'md'
    disabled?: boolean
    ariaLabel?: string
  }>(),
  { min: 0, max: 999999, step: 1, size: 'md' },
)

const emit = defineEmits<{ (e: 'update:modelValue', v: number): void }>()

const text = ref(String(props.modelValue))

watch(
  () => props.modelValue,
  (v) => {
    if (Number(text.value) !== v) text.value = String(v)
  },
)

function clamp(n: number): number {
  const min = props.min ?? 0
  const max = props.max ?? Number.MAX_SAFE_INTEGER
  return Math.min(max, Math.max(min, n))
}

function onInput(e: Event) {
  const el = e.target as HTMLInputElement
  text.value = el.value
  if (el.value.trim() === '') return
  const n = Number(el.value)
  if (Number.isFinite(n)) emit('update:modelValue', clamp(n))
}

function onBlur() {
  text.value = String(props.modelValue)
}
</script>

<style scoped>
.num {
  display: flex;
  align-items: center;
  gap: 6px;
  height: 38px;
  padding: 0 12px;
  background: var(--panel-2);
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  transition: border-color var(--t), box-shadow var(--t), background var(--t);
  min-width: 0;
}

.num.is-sm {
  height: 32px;
  border-radius: var(--r-xs);
}

.num:focus-within {
  border-color: rgba(99, 102, 241, 0.6);
  box-shadow: 0 0 0 3px var(--brand-soft);
  background: var(--panel-solid);
}

.num input {
  width: 100%;
  min-width: 0;
  height: 100%;
  background: transparent;
  border: 0;
  outline: 0;
  color: var(--text);
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
  font-size: 13.5px;
  -moz-appearance: textfield;
  appearance: textfield;
}

.num input::-webkit-outer-spin-button,
.num input::-webkit-inner-spin-button {
  -webkit-appearance: none;
  margin: 0;
}

.num input::placeholder {
  color: var(--text-faint);
}

.suffix {
  font-size: 11.5px;
  color: var(--text-faint);
  white-space: nowrap;
}
</style>

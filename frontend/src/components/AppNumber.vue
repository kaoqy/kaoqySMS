<template>
  <label class="num" :class="{ 'is-sm': size === 'sm', 'is-disabled': disabled }">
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
  min-height: var(--control-h);
  padding: 0 12px;
  background: var(--surface);
  border: 1px solid var(--control-line);
  border-radius: var(--r-sm);
  transition:
    border-color var(--t),
    box-shadow var(--t),
    background var(--t);
  min-width: 0;
}

.num.is-sm { min-height: 40px; border-radius: var(--r-xs); }
.num.is-sm input { min-height: 38px; }
@media (pointer: coarse) {
  .num.is-sm { min-height: 44px; }
  .num.is-sm input { min-height: 42px; }
}
.num.is-disabled { opacity: .58; }

.num:hover {
  border-color: var(--line-strong);
}

.num:focus-within {
  border-color: var(--acc-line);
  box-shadow: var(--sh-focus);
  background: var(--glass-bg);
}

.num input {
  width: 100%;
  min-width: 0;
  min-height: calc(var(--control-h) - 2px);
  background: transparent;
  border: 0;
  outline: 0;
  color: var(--ink-1);
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
  font-size: var(--fs-13);
  -moz-appearance: textfield;
  appearance: textfield;
}

.num input:focus-visible {
  outline: none;
}

.num input::-webkit-outer-spin-button,
.num input::-webkit-inner-spin-button {
  -webkit-appearance: none;
  margin: 0;
}

.num input::placeholder {
  color: var(--ink-3);
}

.suffix {
  font-size: var(--fs-11);
  color: var(--ink-3);
  white-space: nowrap;
}
</style>

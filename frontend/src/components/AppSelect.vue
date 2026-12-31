<template>
  <div class="sel" :class="{ 'is-disabled': disabled }">
    <select :id="inputId" :value="modelValue" :disabled="disabled" :aria-label="ariaLabel" :aria-describedby="describedBy" @change="onChange">
      <option v-for="o in options" :key="o.value" :value="o.value">{{ o.label }}</option>
    </select>
    <Icon name="chevronDown" :size="14" class="chev" />
  </div>
</template>

<script setup lang="ts">
import Icon from './Icon.vue'

withDefaults(defineProps<{
  modelValue: string
  options: { label: string; value: string }[]
  ariaLabel?: string
  disabled?: boolean
  inputId?: string
  describedBy?: string
}>(), { disabled: false })

const emit = defineEmits<{ (e: 'update:modelValue', v: string): void }>()

function onChange(e: Event) {
  const el = e.target as HTMLSelectElement
  emit('update:modelValue', el.value)
}
</script>

<style scoped>
.sel {
  position: relative;
  display: flex;
  align-items: center;
  min-width: 0;
}

.sel select {
  width: 100%;
  min-height: 44px;
  padding: 0 34px 0 12px;
  border: 1px solid var(--control-line);
  border-radius: var(--r-sm);
  background: var(--surface);
  color: var(--ink-1);
  font-family: inherit;
  font-size: var(--fs-13);
  cursor: pointer;
  appearance: none;
  -webkit-appearance: none;
  transition:
    border-color var(--t),
    box-shadow var(--t),
    background var(--t);
}

.sel select:hover:not(:disabled) {
  border-color: var(--line-strong);
}

.sel.is-disabled { opacity: .58; }
.sel select:disabled { cursor: not-allowed; }

.sel select:focus-visible {
  outline: none;
  border-color: var(--acc-line);
  box-shadow: var(--sh-focus);
}

.sel select option {
  background: var(--surface);
  color: var(--ink-1);
}

.chev {
  position: absolute;
  right: 12px;
  color: var(--ink-3);
  pointer-events: none;
}
</style>

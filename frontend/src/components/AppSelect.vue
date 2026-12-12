<template>
  <div class="sel">
    <select :value="modelValue" :aria-label="ariaLabel" @change="onChange">
      <option v-for="o in options" :key="o.value" :value="o.value">{{ o.label }}</option>
    </select>
    <Icon name="chevronDown" :size="14" class="chev" />
  </div>
</template>

<script setup lang="ts">
import Icon from './Icon.vue'

defineProps<{
  modelValue: string
  options: { label: string; value: string }[]
  ariaLabel?: string
}>()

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
  height: 38px;
  padding: 0 34px 0 12px;
  border: 1px solid var(--line);
  border-radius: var(--r-sm);
  background: var(--panel-2);
  color: var(--text);
  font-family: inherit;
  font-size: 13.5px;
  cursor: pointer;
  appearance: none;
  -webkit-appearance: none;
  transition: border-color var(--t), box-shadow var(--t), background var(--t);
}

.sel select:focus-visible {
  outline: none;
  border-color: rgba(99, 102, 241, 0.6);
  box-shadow: 0 0 0 3px var(--brand-soft);
}

.sel select option {
  background: var(--panel-solid);
  color: var(--text);
}

.chev {
  position: absolute;
  right: 12px;
  color: var(--text-faint);
  pointer-events: none;
}
</style>

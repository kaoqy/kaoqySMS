<template>
  <div class="desk-filters" role="group" :aria-label="label">
    <button
      v-for="option in options"
      :key="option.value"
      type="button"
      :aria-pressed="option.value === modelValue"
      @click="emit('update:modelValue', option.value)"
    >
      {{ option.label }}
    </button>
  </div>
</template>

<script setup lang="ts">
defineProps<{
  modelValue: string
  label: string
  options: readonly { value: string; label: string }[]
}>()

const emit = defineEmits<{ 'update:modelValue': [value: string] }>()
</script>

<style scoped>
.desk-filters {
  display: flex;
  flex-wrap: wrap;
  min-width: 0;
  gap: 2px 12px;
}

button {
  min-height: 40px;
  padding: 6px 2px;
  border: 0;
  border-bottom: 2px solid transparent;
  border-radius: 0;
  background: none;
  color: var(--ink-2);
  font: inherit;
  font-size: var(--fs-13, 13px);
  cursor: pointer;
}

button:hover,
button[aria-pressed='true'] {
  color: var(--acc);
}

button[aria-pressed='true'] {
  border-bottom-color: currentColor;
  font-weight: 700;
}

@media (pointer: coarse) {
  button { min-height: 44px; }
}
</style>

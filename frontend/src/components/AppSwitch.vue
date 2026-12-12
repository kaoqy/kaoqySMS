<template>
  <button
    type="button"
    role="switch"
    class="sw"
    :class="[size === 'sm' ? 'is-sm' : '']"
    :aria-checked="modelValue ? 'true' : 'false'"
    :aria-label="ariaLabel"
    :disabled="disabled"
    @click="toggle"
  >
    <span class="knob" />
  </button>
</template>

<script setup lang="ts">
const props = withDefaults(
  defineProps<{
    modelValue: boolean
    disabled?: boolean
    size?: 'sm' | 'md'
    ariaLabel?: string
  }>(),
  { size: 'md' },
)

const emit = defineEmits<{ (e: 'update:modelValue', v: boolean): void }>()

function toggle() {
  if (props.disabled) return
  emit('update:modelValue', !props.modelValue)
}
</script>

<style scoped>
.sw {
  position: relative;
  width: 40px;
  height: 23px;
  flex: none;
  padding: 0;
  border: 1px solid var(--line-strong);
  border-radius: var(--r-full);
  background: var(--glass-bg-3);
  cursor: pointer;
  transition:
    background var(--t),
    border-color var(--t),
    box-shadow var(--t);
}

.sw.is-sm {
  width: 34px;
  height: 20px;
}

.sw:hover:not(:disabled) {
  border-color: var(--acc-line);
}

.sw[aria-checked='true'] {
  background: var(--acc-soft);
  border-color: var(--acc-line);
  box-shadow: inset 0 0 0 1px var(--acc-line);
}

.sw:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.knob {
  position: absolute;
  top: 50%;
  left: 3px;
  width: 15px;
  height: 15px;
  border-radius: 50%;
  background: var(--ink-3);
  transform: translateY(-50%);
  transition:
    left var(--t),
    width var(--t),
    background var(--t);
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.35);
}

.sw.is-sm .knob {
  width: 12px;
  height: 12px;
  left: 3px;
}

.sw[aria-checked='true'] .knob {
  left: calc(100% - 18px);
  background: var(--acc-1);
  box-shadow: 0 0 10px -1px var(--acc-1);
}

.sw.is-sm[aria-checked='true'] .knob {
  left: calc(100% - 15px);
}
</style>

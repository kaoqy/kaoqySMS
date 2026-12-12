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
  border: 1px solid var(--line-2);
  border-radius: var(--r-full);
  background: var(--panel-3);
  cursor: pointer;
  transition: background var(--t), border-color var(--t);
}

.sw.is-sm {
  width: 34px;
  height: 20px;
}

.sw[aria-checked='true'] {
  background: var(--grad);
  border-color: transparent;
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
  background: #fff;
  transform: translateY(-50%);
  transition: left var(--t), width var(--t);
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.35);
}

.sw.is-sm .knob {
  width: 12px;
  height: 12px;
  left: 3px;
}

.sw[aria-checked='true'] .knob {
  left: calc(100% - 18px);
}

.sw.is-sm[aria-checked='true'] .knob {
  left: calc(100% - 15px);
}
</style>

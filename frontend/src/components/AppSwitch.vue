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
  width: 48px;
  height: var(--touch);
  flex: none;
  padding: 0;
  border: 0;
  border-radius: var(--r-full);
  background: transparent;
  cursor: pointer;
  transition:
    background var(--t),
    border-color var(--t),
    box-shadow var(--t);
}

.sw.is-sm { width: 42px; }
/* 视觉轨道与 44px 触摸区分离，开关外观不变、点按面积达标。 */
.sw::before {
  content: ''; position: absolute; inset: 50% 4px auto; height: 23px;
  transform: translateY(-50%);
  border: 1px solid var(--line-strong); border-radius: var(--r-full);
  background: var(--muted-surface-2);
  transition: background var(--t), border-color var(--t);
}
.sw.is-sm::before { inset-inline: 4px; height: 20px; }

.sw:hover:not(:disabled)::before { border-color: var(--acc-line); }
.sw[aria-checked='true']::before { background: var(--acc); border-color: var(--acc); }

.sw:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.knob {
  position: absolute;
  top: 50%;
  left: 8px;
  width: 15px;
  height: 15px;
  border-radius: 50%;
  background: var(--ink-3);
  transform: translateY(-50%);
  transition:
    left var(--t),
    width var(--t),
    background var(--t);
  box-shadow: 0 1px 3px color-mix(in srgb, var(--ink-1) 35%, transparent);
}

.sw.is-sm .knob { width: 12px; height: 12px; left: 8px; }

.sw[aria-checked='true'] .knob {
  left: calc(100% - 23px);
  background: var(--on-acc);
  box-shadow: none;
}

.sw.is-sm[aria-checked='true'] .knob {
  left: calc(100% - 20px);
}
</style>

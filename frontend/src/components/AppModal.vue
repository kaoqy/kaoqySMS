<template>
  <Teleport to="body">
    <Transition name="sheet">
      <div v-if="modelValue" class="overlay" @mousedown.self="onBackdrop">
        <div
          class="modal"
          :class="{ wide }"
          role="dialog"
          aria-modal="true"
          :aria-labelledby="titleId"
          @keydown.esc.stop="close"
        >
          <header class="modal-head">
            <div class="titles">
              <h3 :id="titleId">{{ title }}</h3>
              <p v-if="subtitle">{{ subtitle }}</p>
            </div>
            <button type="button" class="x" aria-label="关闭弹窗" @click="close">
              <Icon name="x" :size="16" />
            </button>
          </header>
          <div class="modal-body">
            <slot />
          </div>
          <footer v-if="$slots.footer" class="modal-foot">
            <slot name="footer" />
          </footer>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
import { onUnmounted, watch } from 'vue'
import Icon from './Icon.vue'

let seq = 0
const titleId = `sheet-title-${++seq}-${Math.random().toString(36).slice(2, 7)}`

const props = withDefaults(
  defineProps<{
    modelValue: boolean
    title: string
    subtitle?: string
    wide?: boolean
    closeOnBackdrop?: boolean
  }>(),
  { subtitle: '', wide: false, closeOnBackdrop: true },
)

const emit = defineEmits<{ (e: 'update:modelValue', v: boolean): void }>()

function close() {
  emit('update:modelValue', false)
}

function onBackdrop() {
  if (props.closeOnBackdrop) close()
}

function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape' && props.modelValue) close()
}

watch(
  () => props.modelValue,
  (open) => {
    if (typeof document === 'undefined') return
    if (open) {
      document.addEventListener('keydown', onKey)
      document.body.style.overflow = 'hidden'
    } else {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = ''
    }
  },
)

onUnmounted(() => {
  if (typeof document === 'undefined') return
  document.removeEventListener('keydown', onKey)
  document.body.style.overflow = ''
})
</script>

<style scoped>
.overlay {
  position: fixed;
  inset: 0;
  z-index: var(--z-modal);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--sp-4);
  background: var(--veil);
  backdrop-filter: blur(var(--blur-sm));
  -webkit-backdrop-filter: blur(var(--blur-sm));
}

.modal {
  position: relative;
  width: min(520px, 100%);
  max-height: calc(100vh - 40px);
  display: flex;
  flex-direction: column;
  background: var(--surface);
  border: 1px solid var(--line-strong);
  border-radius: var(--r-xl);
  box-shadow: var(--sh-2);
  overflow: hidden;
}

.modal.wide {
  width: min(660px, 100%);
}

/* 顶部一道极光描边（实色，不用渐变） */
.modal::before {
  content: '';
  position: absolute;
  inset: 0 0 auto;
  height: 1px;
  background: var(--acc-line);
}

.modal-head {
  display: flex;
  align-items: flex-start;
  gap: var(--sp-3);
  padding: 16px 18px 13px;
  border-bottom: 1px solid var(--line);
}

.titles {
  min-width: 0;
  flex: 1;
}

h3 {
  font-size: var(--fs-16);
  font-weight: var(--fw-bold);
  letter-spacing: var(--ls-tight);
  line-height: var(--lh-snug);
  color: var(--ink-1);
}

p {
  margin-top: 3px;
  font-size: var(--fs-12);
  color: var(--ink-3);
  line-height: var(--lh-snug);
}

.x {
  width: 28px;
  height: 28px;
  flex: none;
  display: grid;
  place-items: center;
  border: 1px solid transparent;
  border-radius: var(--r-xs);
  background: transparent;
  color: var(--ink-3);
  cursor: pointer;
  transition:
    color var(--t),
    background var(--t),
    border-color var(--t);
}

.x:hover {
  color: var(--ink-1);
  background: var(--glass-bg-2);
  border-color: var(--line);
}

.modal-body {
  padding: 18px;
  display: flex;
  flex-direction: column;
  gap: var(--sp-4);
  overflow-y: auto;
}

.modal-foot {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: var(--sp-2);
  padding: 13px 18px;
  border-top: 1px solid var(--line);
  background: var(--glass-bg-2);
}

.sheet-enter-active,
.sheet-leave-active {
  transition: opacity var(--dur-2) var(--ease-out);
}

.sheet-enter-active .modal,
.sheet-leave-active .modal {
  transition: transform var(--dur-3) var(--ease-out);
}

.sheet-enter-from,
.sheet-leave-to {
  opacity: 0;
}

.sheet-enter-from .modal,
.sheet-leave-to .modal {
  transform: translateY(10px) scale(0.99);
}

@media (prefers-reduced-motion: reduce) {
  .sheet-enter-from .modal,
  .sheet-leave-to .modal {
    transform: none;
  }
}
</style>

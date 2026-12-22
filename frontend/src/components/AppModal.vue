<template>
  <Teleport to="body">
    <dialog ref="dialog" class="modal dialog-panel" :class="{ wide }" :aria-labelledby="titleId" :aria-describedby="subtitle ? subtitleId : undefined"
      @cancel.prevent="requestClose" @close="onClose" @click.self="onBackdrop">
      <div class="dialog-content">
        <header class="modal-head">
          <div>
            <h3 :id="titleId">{{ title }}</h3>
            <p v-if="subtitle" :id="subtitleId">{{ subtitle }}</p>
          </div>
          <button type="button" class="btn btn-ghost btn-icon" aria-label="关闭弹窗" autofocus @click="requestClose">
            <Icon name="x" :size="19" />
          </button>
        </header>
        <div class="modal-body"><slot /></div>
        <footer v-if="$slots.footer" class="modal-foot"><slot name="footer" /></footer>
      </div>
    </dialog>
  </Teleport>
</template>

<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'
import Icon from './Icon.vue'

const props = withDefaults(defineProps<{ modelValue: boolean; title: string; subtitle?: string; wide?: boolean; closeOnBackdrop?: boolean }>(),
  { subtitle: '', wide: false, closeOnBackdrop: true })
const emit = defineEmits<{ (e: 'update:modelValue', v: boolean): void }>()
const dialog = ref<HTMLDialogElement | null>(null)
const uid = Math.random().toString(36).slice(2)
const titleId = `app-modal-title-${uid}`
const subtitleId = `app-modal-subtitle-${uid}`
let opener: HTMLElement | null = null
let disposing = false

function requestClose() { emit('update:modelValue', false) }
function onBackdrop(event: MouseEvent) {
  const box = dialog.value?.getBoundingClientRect()
  if (props.closeOnBackdrop && box && (event.clientX < box.left || event.clientX > box.right ||
    event.clientY < box.top || event.clientY > box.bottom)) requestClose()
}
function onClose() {
  if (dialog.value?.open) return
  if (!disposing && props.modelValue) requestClose()
  if (!disposing && opener?.isConnected) opener.focus({ preventScroll: true })
  opener = null
}
watch([dialog, () => props.modelValue], ([el, open]) => {
  if (!el) return
  if (open && !el.open) {
    opener = document.activeElement instanceof HTMLElement ? document.activeElement : null
    el.showModal()
  } else if (!open && el.open) {
    el.close()
  }
}, { flush: 'post' })
onBeforeUnmount(() => {
  if (!dialog.value?.open) return
  disposing = true
  opener = null
  dialog.value.close()
})
</script>

<style scoped>
.dialog-panel {
  padding: 0; margin: auto; max-width: calc(100vw - 28px); overflow: hidden;
}
.dialog-panel::backdrop { background: var(--overlay); }
.dialog-content { display: flex; flex-direction: column; max-height: min(760px, calc(100dvh - 40px)); }
.modal-head { align-items: start; }
.modal-head > div { min-width: 0; overflow-wrap: anywhere; }
.modal-head h3 { margin-top: 7px; }
.modal-body { overscroll-behavior: contain; }
</style>

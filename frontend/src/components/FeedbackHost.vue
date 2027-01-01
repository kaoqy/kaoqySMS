<template>
  <!-- Toast 栈：error 用 assertive，其余 polite；视觉右上、移动端全宽贴边 -->
  <div class="toast-stack" aria-atomic="false">
    <div
      v-for="toast in toasts"
      :key="toast.id"
      class="toast"
      :class="[toast.tone, { leaving: toast.leaving }]"
      :role="toast.tone === 'error' ? 'alert' : 'status'"
      :aria-live="toast.tone === 'error' ? 'assertive' : 'polite'"
      @mouseenter="pauseToast(toast.id)"
      @mouseleave="resumeToast(toast.id)"
      @focusin="pauseToast(toast.id)"
      @focusout="resumeToast(toast.id)"
    >
      <span class="toast-icon" aria-hidden="true">{{ iconFor(toast.tone) }}</span>
      <span class="toast-text">{{ toast.text }}</span>
      <button
        v-if="toast.action" type="button" class="toast-action"
        :disabled="toast.actionBusy" :aria-busy="toast.actionBusy || undefined"
        @click="runToastAction(toast.id)"
      >{{ toast.action.label }}</button>
      <button type="button" class="toast-close" aria-label="关闭提示" @click="closeToast(toast.id)">×</button>
    </div>
  </div>

  <!-- 确认框：原生 dialog 保证焦点陷阱与 Esc；危险操作默认聚焦取消 -->
  <dialog
    v-if="confirm"
    ref="dialogEl"
    class="modal confirm-modal"
    :aria-labelledby="`confirm-title-${confirm.id}`"
    :aria-describedby="confirm.content ? `confirm-body-${confirm.id}` : undefined"
    @cancel.prevent="onCancel"
    @click.self="onCancel"
  >
    <div class="modal-head">
      <div>
        <h3 :id="`confirm-title-${confirm.id}`">{{ confirm.title }}</h3>
      </div>
      <span class="confirm-badge" :class="{ danger: confirm.danger }" aria-hidden="true">!</span>
    </div>
    <div v-if="confirm.content" class="modal-body">
      <p :id="`confirm-body-${confirm.id}`" class="confirm-content">{{ confirm.content }}</p>
    </div>
    <div class="modal-foot">
      <button ref="negativeEl" type="button" class="btn btn-outline" :disabled="confirm.busy" @click="settle(false)">
        {{ confirm.negativeText }}
      </button>
      <button
        ref="positiveEl"
        type="button"
        class="btn"
        :class="confirm.danger ? 'btn-danger-solid' : 'btn-primary'"
        :disabled="confirm.busy"
        :aria-busy="confirm.busy || undefined"
        @click="settle(true)"
      >
        <span v-if="confirm.busy" class="spin" aria-hidden="true" />
        {{ confirm.positiveText }}
      </button>
    </div>
  </dialog>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { closeToast, feedbackState, pauseToast, resumeToast, runToastAction, settleConfirm, type ToastTone } from '@/feedback'

const toasts = computed(() => feedbackState.toasts)
const confirm = computed(() => feedbackState.confirm)

const dialogEl = ref<HTMLDialogElement | null>(null)
const negativeEl = ref<HTMLButtonElement | null>(null)
const positiveEl = ref<HTMLButtonElement | null>(null)
let returnFocus: HTMLElement | null = null

function iconFor(tone: ToastTone): string {
  return tone === 'success' ? '✓' : tone === 'error' ? '✕' : tone === 'warning' ? '!' : 'i'
}

watch(confirm, async (value, old) => {
  if (value && !old) {
    returnFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null
    await nextTick()
    dialogEl.value?.showModal()
    // 危险操作默认落在取消，防止回车误触；普通确认落在确定。
    ;(value.danger ? negativeEl.value : positiveEl.value)?.focus()
  } else if (!value && old) {
    returnFocus?.focus?.()
    returnFocus = null
  }
})

function onCancel(): void {
  if (!confirm.value?.busy) void settleConfirm(false)
}

function settle(ok: boolean): void {
  void settleConfirm(ok)
}
</script>

<style scoped>
.toast-stack {
  position: fixed;
  top: max(14px, env(safe-area-inset-top));
  right: max(14px, env(safe-area-inset-right));
  z-index: var(--z-toast);
  display: flex;
  flex-direction: column;
  gap: 8px;
  width: min(380px, calc(100vw - 28px));
  pointer-events: none;
}
.toast {
  pointer-events: auto;
  display: flex;
  align-items: flex-start;
  gap: 9px;
  padding: 11px 8px 11px 13px;
  border: 1px solid var(--line-strong);
  border-left: 3px solid var(--ink-3);
  border-radius: var(--r-md);
  background: var(--surface);
  color: var(--ink-1);
  box-shadow: var(--sh-2);
  font-size: var(--fs-13);
  line-height: var(--lh-snug);
  animation: toast-in var(--dur-3) var(--ease-out);
}
.toast.leaving { opacity: 0; transform: translateY(-4px); transition: opacity var(--dur-2), transform var(--dur-2); }
.toast.success { border-left-color: var(--ok); }
.toast.error { border-left-color: var(--bad); }
.toast.warning { border-left-color: var(--warn); }
.toast.info { border-left-color: var(--info); }
.toast-icon {
  flex: none;
  display: grid;
  place-items: center;
  width: 20px;
  height: 20px;
  margin-top: 1px;
  border-radius: 50%;
  font-size: var(--fs-11);
  font-weight: var(--fw-bold);
  background: var(--muted-surface);
  color: var(--ink-2);
}
.toast.success .toast-icon { background: var(--ok-soft); color: var(--ok); }
.toast.error .toast-icon { background: var(--bad-soft); color: var(--bad); }
.toast.warning .toast-icon { background: var(--warn-soft); color: var(--warn); }
.toast.info .toast-icon { background: var(--info-soft); color: var(--info); }
.toast-text { flex: 1; min-width: 0; overflow-wrap: anywhere; padding-top: 2px; }
.toast-action {
  flex: none; min-height: 32px; padding: 0 10px; margin: -4px 0;
  border: 1px solid var(--line-strong); border-radius: var(--r-sm);
  background: var(--muted-surface); color: var(--acc);
  font-weight: var(--fw-bold); cursor: pointer;
}
.toast-action:hover:not(:disabled) { background: var(--acc-soft); }
.toast-action:disabled { opacity: .55; cursor: wait; }
.toast-close {
  flex: none;
  width: 32px;
  height: 32px;
  margin: -4px 0;
  border: 0;
  border-radius: var(--r-sm);
  background: transparent;
  color: var(--ink-3);
  font-size: 18px;
  line-height: 1;
  cursor: pointer;
}
.toast-close:hover { background: var(--muted-surface); color: var(--ink-1); }
@keyframes toast-in {
  from { opacity: 0; transform: translateY(-6px); }
  to { opacity: 1; transform: none; }
}
@media (max-width: 560px) {
  .toast-stack { left: 14px; right: 14px; width: auto; }
  .toast-close { width: var(--touch); height: var(--touch); margin-block: -8px; }
}

.confirm-modal { padding: 0; }
.confirm-modal::backdrop { background: var(--overlay); }
.confirm-badge {
  flex: none;
  display: grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: 50%;
  background: var(--info-soft);
  color: var(--info);
  font-weight: var(--fw-bold);
}
.confirm-badge.danger { background: var(--warn-soft); color: var(--warn); }
.confirm-content { color: var(--ink-2); overflow-wrap: anywhere; white-space: pre-line; }
.btn-danger-solid { background: var(--bad); color: var(--on-bad); }
.btn-danger-solid:not(:disabled):hover { filter: brightness(1.08); box-shadow: var(--sh-1); }
</style>

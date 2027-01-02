<template>
  <AppModal :model-value="modelValue" title="发送短信"
    :subtitle="phoneDisplay ? `从 ${phoneDisplay} 发出` : undefined"
    :close-on-backdrop="!sending" @update:model-value="setOpen">
    <form class="send-form" @submit.prevent="send">
      <p v-if="quota" class="quota-line">
        <span class="pill" :class="quotaTone(quota)">{{ quotaText(quota) }}</span>
        <span class="faint">每 Dial 账号共 {{ quota.limit }} 条，已用 {{ quota.used }} 条</span>
      </p>
      <div class="form-field">
        <span>收件号码 *</span>
        <AppInput v-model="to" mono placeholder="+14155550123" ariaLabel="收件号码（E.164）"
          autocomplete="off" :disabled="sending" />
        <p class="faint form-hint">E.164 格式（含国家码，如 +14155550123 / +8613800138000）。</p>
      </div>
      <div class="form-field">
        <span>短信内容 *</span>
        <textarea v-model="content" class="form-textarea" rows="4" maxlength="1600"
          placeholder="输入要发送的短信内容" aria-label="短信内容" :disabled="sending" />
        <p class="faint form-hint"><span class="mono">{{ content.length }}</span>/1600 字符</p>
      </div>
      <p class="notice warn" role="note">
        <Icon name="alert" :size="15" />
        <span>Virtual 号发美国号码可能需 10DLC 注册被拒；被上游拒绝时不占配额。发送非幂等，失败不会自动重试。</span>
      </p>
      <p v-if="error" class="notice bad" role="alert">{{ error }}</p>
      <div class="form-actions">
        <AppButton variant="ghost" :disabled="sending" @click="setOpen(false)">取消</AppButton>
        <AppButton type="submit" variant="primary" :loading="sending"
          :disabled="quota !== null && quota.remaining <= 0">
          {{ quota && quota.remaining <= 0 ? '配额已用完' : '发送' }}
        </AppButton>
      </div>
    </form>
  </AppModal>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { useMessage } from '@/feedback'
import AppButton from './AppButton.vue'
import AppInput from './AppInput.vue'
import AppModal from './AppModal.vue'
import Icon from './Icon.vue'
import { apiPost, ApiError } from '@/api/client'
import type { SendSmsResult, SmsSendQuota } from '@/api/types'
import { normalizeE164, normalizeQuota, quotaText, quotaTone, validateSmsSend } from '@/utils/dial'

const props = withDefaults(defineProps<{
  modelValue: boolean
  /** 管理员入口传号码 id；站点入口传 endpoint（二选一）。 */
  numberId?: number | null
  endpoint?: string
  phoneDisplay?: string
  quota?: SmsSendQuota | null
}>(), { numberId: null, endpoint: '', phoneDisplay: '', quota: null })

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  sent: [result: SendSmsResult]
}>()
const message = useMessage()
const to = ref('')
const content = ref('')
const sending = ref(false)
const error = ref('')
let version = 0

function setOpen(value: boolean) {
  if (!value && sending.value) return
  emit('update:modelValue', value)
}

watch(() => props.modelValue, (open) => {
  version++
  if (!open) {
    // 关闭即清收件号码与内容，不留在表单状态中。
    to.value = ''
    content.value = ''
    error.value = ''
    sending.value = false
  }
})

async function send() {
  const endpoint = props.endpoint
    || (props.numberId !== null ? `/admin/numbers/${props.numberId}/sms/send` : '')
  if (sending.value || !endpoint) return
  const invalid = validateSmsSend(to.value, content.value)
  if (invalid) { error.value = invalid; return }
  const ticket = version
  sending.value = true
  error.value = ''
  try {
    const result = await apiPost<SendSmsResult>(endpoint, {
      to: normalizeE164(to.value),
      content: content.value.trim(),
    })
    if (ticket !== version) return
    const quota = normalizeQuota(result.sms_send_quota)
    message.success(quota ? `短信已发送（${quotaText(quota)}）` : '短信已发送')
    emit('sent', result)
    emit('update:modelValue', false)
  } catch (err) {
    if (ticket !== version) return
    error.value = err instanceof ApiError ? err.message : '发送失败，请稍后重试'
  } finally {
    if (ticket === version) sending.value = false
  }
}
</script>

<style scoped>
.send-form { display: grid; gap: 12px; min-width: 0; overflow-wrap: anywhere; }
.quota-line { display: flex; flex-wrap: wrap; align-items: center; gap: 5px 9px; font-size: var(--fs-12, 12px); }
.form-hint { font-size: var(--fs-12, 12px); }
.form-textarea {
  width: 100%; min-width: 0; padding: 9px 11px; resize: vertical;
  border: 1px solid var(--control-line); border-radius: var(--r-sm);
  background: var(--surface); color: var(--ink-1); font-size: var(--fs-13, 13px);
}
.form-textarea:focus-visible { outline: none; border-color: var(--acc); box-shadow: var(--sh-focus); }
.send-form .notice { align-items: flex-start; }
.send-form .notice > svg { flex: none; margin-top: 2px; }
@media (pointer: coarse) { .form-actions .btn { min-height: 44px; } }
</style>

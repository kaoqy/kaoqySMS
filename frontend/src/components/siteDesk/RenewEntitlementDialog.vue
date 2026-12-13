<template>
  <AppModal :model-value="!!number" :title="result ? '续期完成' : '续期使用期'" :close-on-backdrop="false"
    @update:model-value="close">
    <template v-if="number">
      <div v-if="result" class="sd-stack sd-dialog-copy">
        <p class="notice ok" role="status" tabindex="-1" ref="noticeEl">
          <Icon name="checkCircle" :size="17" />
          {{ result.already_renewed ? '这笔续期已完成，未重复扣减兑换码。' : '站点使用期已延长。' }}
        </p>
        <dl class="renew-facts">
          <div><dt>号码</dt><dd class="mono">{{ formatPhone(number.phone_number, number.phone_display) }}</dd></div>
          <div><dt>本次增加</dt><dd>{{ result.entitlement_days }} 天</dd></div>
          <div><dt>使用期至（本机时间）</dt><dd class="mono">{{ result.expire_at ? dateTime(result.expire_at) : '长期' }}</dd></div>
        </dl>
      </div>
      <form v-else class="sd-stack sd-dialog-copy" id="site-renew" @submit.prevent="submit">
        <dl class="renew-facts">
          <div><dt>号码</dt><dd class="mono">{{ formatPhone(number.phone_number, number.phone_display) }}</dd></div>
          <div><dt>当前剩余</dt><dd>{{ remainingText }}</dd></div>
        </dl>
        <p class="renew-note">
          续期只延长你在本站的使用期，不会改变号码的运营商服务期；管理员会收到真实续费提醒。
        </p>
        <div class="field">
          <label class="field-label" for="site-renew-code">兑换码</label>
          <AppInput v-model="code" input-id="site-renew-code" icon="ticket" mono described-by="site-renew-hint"
            :maxlength="64" :disabled="submitting" autofocus required />
          <p id="site-renew-hint" class="field-hint">续期会使用该码的 1 次兑换机会。请勿分享未使用的码。</p>
        </div>
        <p v-if="error" class="notice bad" role="alert"><Icon name="alert" :size="17" />{{ error }}</p>
      </form>
    </template>
    <template #footer>
      <AppButton variant="ghost" :disabled="submitting" @click="close(false)">{{ result ? '关闭' : '取消' }}</AppButton>
      <AppButton v-if="!result" type="submit" form="site-renew" variant="primary" :loading="submitting">
        {{ submitting ? '正在续期…' : '确认续期' }}
      </AppButton>
    </template>
  </AppModal>
</template>

<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import AppModal from '@/components/AppModal.vue'
import Icon from '@/components/Icon.vue'
import { ApiError, apiPost } from '@/api/client'
import type { SiteNumber, SiteRedeemResult } from '@/api/siteTypes'
import { formatPhone } from '@/utils/format'
import { dateTime } from '@/utils/time'

const props = defineProps<{ number: SiteNumber | null }>()
const emit = defineEmits<{ close: []; renewed: [result: SiteRedeemResult] }>()
const code = ref('')
const submitting = ref(false)
const error = ref('')
const result = ref<SiteRedeemResult | null>(null)
const noticeEl = ref<HTMLElement | null>(null)
const remainingText = computed(() => {
  const days = props.number?.days_left
  if (days === null || days === undefined) return '长期有效'
  return days > 0 ? `约 ${days} 天` : '已结束'
})

function reset() {
  code.value = ''
  error.value = ''
  result.value = null
}
watch(() => props.number, reset)
function close(open: boolean) {
  if (open || submitting.value) return
  emit('close')
}
async function submit() {
  if (!props.number || submitting.value) return
  const submitted = code.value.trim()
  if (!submitted) {
    error.value = '请输入兑换码。'
    return
  }
  submitting.value = true
  error.value = ''
  try {
    const data = await apiPost<SiteRedeemResult>(`/site/my/numbers/${props.number.id}/renew`, { code: submitted })
    result.value = data
    code.value = ''
    emit('renewed', data)
    await nextTick()
    noticeEl.value?.focus()
  } catch (err) {
    if (err instanceof ApiError && err.status === 429) {
      error.value = '请求过于频繁，请稍后再试。'
    } else if (err instanceof ApiError && err.status && err.status < 500) {
      error.value = err.message.split(submitted).join('••••')
    } else {
      error.value = '暂时无法确认续期结果，请用同一码重试，或在兑换记录中查看。'
    }
  } finally {
    submitting.value = false
  }
}
</script>

<style scoped>
.renew-facts { display: grid; gap: 6px; padding-block: var(--sp-2); border-block: 1px solid var(--line); }
.renew-facts > div { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 4px 12px; }
.renew-facts dt { color: var(--ink-3); }
.renew-facts dd { margin: 0; font-weight: var(--fw-semibold); }
.renew-note { padding: 9px 11px; border-left: 2px solid var(--acc); background: var(--acc-soft-2); color: var(--ink-2); font-size: var(--fs-13); }
</style>

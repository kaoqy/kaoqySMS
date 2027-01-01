<template>
  <AppModal :model-value="!!number" title="私有短信收件箱" :subtitle="displayNumber" wide @update:model-value="close">
    <template v-if="number">
      <div v-if="snapshot" class="inbox-hero">
        <div class="inbox-hero-main">
          <p class="eyebrow">ASSIGNED INBOX</p>
          <p class="inbox-hero-count"><strong class="mono">{{ formatInt(snapshot.total) }}</strong> 条短信<span v-if="snapshot.items.length < snapshot.total"> · 显示最近 {{ snapshot.items.length }} 条</span></p>
          <p class="inbox-hero-note">最近读取：<time class="mono" :datetime="snapshot.fetched_at">{{ dateTime(snapshot.fetched_at) }}</time></p>
        </div>
        <CopyButton :text="snapshot.number.phone_number" label="复制号码" variant="outline" />
      </div>
      <p class="sd-note">只显示该号码归属期间收到的短信。后台会持续轮询；点「刷新收件箱」会立即向上游查询一次。请勿公开分享短信或验证码。</p>
      <div v-if="error" class="notice" :class="limited ? 'warn' : 'bad'" :role="limited ? 'status' : 'alert'">
        <Icon :name="limited ? 'clock' : 'alert'" :size="17" /><span>{{ error }}</span>
      </div>
      <SmsList v-if="snapshot || (!error && !unavailable)" :items="snapshot?.items ?? []" :loading="loading && !snapshot"
        empty-title="还没有收到短信" empty-hint="暂时没有归属期间的短信。稍后可重新读取收件箱。" />
    </template>
    <template #footer>
      <AppButton variant="ghost" @click="close(false)">关闭</AppButton>
      <RefreshButton v-if="number && !unavailable && (snapshot || error)" :wait-seconds="wait" :loading="loading"
        :label="snapshot ? '刷新收件箱' : '重试读取'" @refresh="read(!!snapshot)" />
    </template>
  </AppModal>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import AppButton from '@/components/AppButton.vue'
import AppModal from '@/components/AppModal.vue'
import CopyButton from '@/components/CopyButton.vue'
import Icon from '@/components/Icon.vue'
import RefreshButton from '@/components/RefreshButton.vue'
import SmsList from '@/components/SmsList.vue'
import { apiGet, apiPost, ApiError } from '@/api/client'
import type { SiteNumber, SiteSmsSnapshot } from '@/api/siteTypes'
import { formatInt, formatPhone } from '@/utils/format'
import { cooldownSeconds, refreshDeadline } from '@/utils/refresh'
import { dateTime } from '@/utils/time'
import { useClock } from '@/utils/useClock'

const props = defineProps<{ number: SiteNumber | null }>()
const emit = defineEmits<{ close: []; fail: [error: unknown] }>()
const snapshot = ref<SiteSmsSnapshot | null>(null)
const loading = ref(false)
const error = ref('')
const unavailable = ref(false)
const limited = ref(false)
const until = ref(0)
const limitedUntil = ref(0)
const now = useClock()
const wait = computed(() => cooldownSeconds(Math.max(until.value, limitedUntil.value), now.value))
const displayNumber = computed(() => {
  const line = snapshot.value?.number
  return line ? formatPhone(line.phone_number, line.phone_display) : ''
})
let request = 0

function close(open: boolean) { if (!open) emit('close') }
async function read(refresh: boolean) {
  if (!props.number || loading.value) return
  const id = props.number.id
  const currentTime = Date.now()
  if (currentTime < limitedUntil.value || (refresh && currentTime < until.value)) return
  const ticket = ++request
  loading.value = true
  error.value = ''
  limited.value = false
  try {
    const path = `/site/my/numbers/${id}`
    const data = refresh ? await apiPost<SiteSmsSnapshot>(`${path}/refresh`)
      : await apiGet<SiteSmsSnapshot>(`${path}/sms`, { limit: 50 })
    if (ticket !== request) return
    if (data.number.id !== id) {
      snapshot.value = null
      error.value = '收到的收件箱资料与所选号码不符，请重试。'
      return
    }
    snapshot.value = data
    until.value = refreshDeadline(until.value, data.next_refresh_after, Date.now())
  } catch (err) {
    if (ticket !== request) return
    if (err instanceof ApiError && err.status === 429) {
      limitedUntil.value = refreshDeadline(limitedUntil.value, err.retryAfter ?? 30, Date.now())
      limited.value = true
      error.value = '读取过于频繁，请等待倒计时结束后重试。'
    } else if (err instanceof ApiError && err.status === 403) {
      snapshot.value = null
      unavailable.value = true
      error.value = err.message
    } else if (err instanceof ApiError && [401, 404, 410].includes(err.status)) {
      snapshot.value = null
      unavailable.value = true
      error.value = '该号码的收件箱当前不可访问。'
    } else {
      error.value = '暂时无法读取收件箱，请稍后重试。'
    }
    emit('fail', err)
  } finally {
    if (ticket === request) loading.value = false
  }
}
watch(() => props.number, (number) => {
  request++
  snapshot.value = null
  loading.value = false
  error.value = ''
  if (number) {
    until.value = 0
    unavailable.value = false
    if (Date.now() < limitedUntil.value) {
      limited.value = true
      error.value = '读取过于频繁，请等待倒计时结束后重试。'
    } else void read(false)
  }
}, { immediate: true })
onBeforeUnmount(() => { request++; snapshot.value = null })
</script>

<style scoped>
.inbox-hero {
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px 16px;
  padding: 14px 16px; border: 1px solid var(--desk); border-radius: var(--r-lg);
  color: var(--desk-ink); --focus-color: var(--desk-signal);
  background:
    radial-gradient(320px 150px at 100% -50%, var(--desk-soft), transparent 65%),
    radial-gradient(var(--desk-line) 1px, transparent 1px) 0 0 / 20px 20px,
    var(--desk);
}
.inbox-hero .eyebrow { color: var(--desk-signal); }
.inbox-hero-count { margin-top: 3px; font-size: var(--fs-15); }
.inbox-hero-count strong { font-size: var(--fs-21); color: var(--desk-signal); }
.inbox-hero-note { margin-top: 2px; color: var(--desk-dim); font-size: var(--fs-12); }
.inbox-hero :deep(.btn) { color: var(--desk-signal); border-color: var(--desk-line); background: color-mix(in srgb, var(--desk-soft) 55%, transparent); }
.inbox-hero :deep(.btn:hover) { background: var(--desk-soft); }
</style>

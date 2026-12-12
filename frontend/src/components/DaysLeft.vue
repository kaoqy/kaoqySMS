<template>
  <span class="validity" :class="`tone-${result.tone}`">
    <span v-if="dot && result.tone !== 'mute'" class="mark" aria-hidden="true" />
    <span>{{ result.text }}</span>
    <span v-if="flag && result.tone === 'warn'" class="flag">即将到期</span>
  </span>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useClock } from '@/utils/useClock'
import { expiryTimestamp, numberValidity } from '@/utils/expiry'

const props = withDefaults(defineProps<{
  daysLeft?: number | null
  expireAt?: string | null
  remainingSeconds?: number | null
  expired?: boolean
  expiringSoon?: boolean
  dot?: boolean
  flag?: boolean
}>(), { expireAt: null, dot: true, flag: true })
const now = useClock()
const target = computed(() => expiryTimestamp(props.expireAt))
const result = computed(() => {
  // An absolute deadline survives backgrounding, filtering and remounting.
  const seconds = props.remainingSeconds
  const fallback = typeof seconds === 'number' && Number.isFinite(seconds)
    ? (seconds === 0 && !props.expired ? 1 : seconds * 1000) : null
  const ms = target.value === null ? fallback : target.value - now.value
  return numberValidity(ms, props.daysLeft, props.expired, props.expiringSoon)
})
</script>

<style scoped>
.validity {
  display: inline-flex; width: fit-content; max-width: 100%; gap: 5px 7px; align-items: center; flex-wrap: wrap;
  padding: 3px 7px; border-radius: var(--r-xs); background: var(--muted-surface); color: var(--ink-2);
  font-size: var(--fs-12); font-variant-numeric: tabular-nums; font-weight: 630; line-height: 1.35;
}
.mark { width: 5px; height: 5px; flex: none; border-radius: 50%; background: currentColor; }
.tone-ok { color: var(--ok); background: var(--ok-soft); }
.tone-warn { color: var(--warn); background: var(--warn-soft); }
.tone-bad { color: var(--bad); background: var(--bad-soft); }
.flag { border-left: 1px solid currentColor; padding-left: 6px; font-size: var(--fs-11); }
</style>

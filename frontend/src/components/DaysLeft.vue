<template>
  <span class="days" :class="[`tone-${tone}`]">
    <span v-if="showDot" class="dot" aria-hidden="true" />
    <span class="mono">{{ text }}</span>
    <span v-if="expiringSoon && tone === 'warn'" class="flag">即将到期</span>
  </span>
</template>

<script setup lang="ts">
import { computed } from 'vue'

/**
 * 剩余天数胶囊。
 * 后端契约：days_left 为 null 表示"已过期或未知"；
 * 因此过期天数只能从 expire_at 推断——推不出来就老实说"未知"，不编造。
 */
const props = withDefaults(
  defineProps<{
    daysLeft: number | null | undefined
    expireAt?: string | null
    expiringSoon?: boolean
    dot?: boolean
    /** 显示"即将到期"角标 */
    flag?: boolean
  }>(),
  { expireAt: null, expiringSoon: false, dot: true, flag: true },
)

const expiredDays = computed<number | null>(() => {
  if (props.daysLeft !== null && props.daysLeft !== undefined) return null
  if (!props.expireAt) return null
  const t = new Date(props.expireAt).getTime()
  if (Number.isNaN(t)) return null
  const diff = Date.now() - t
  if (diff <= 0) return null
  return Math.max(1, Math.ceil(diff / 86_400_000))
})

const tone = computed<'ok' | 'warn' | 'bad' | 'mute'>(() => {
  if (expiredDays.value !== null) return 'bad'
  const d = props.daysLeft
  if (d === null || d === undefined) return 'mute'
  if (props.expiringSoon || d <= 7) return 'warn'
  return 'ok'
})

const text = computed(() => {
  if (expiredDays.value !== null) return `已过期 ${expiredDays.value} 天`
  const d = props.daysLeft
  if (d === null || d === undefined) return '到期未知'
  if (d <= 0) return '今天到期'
  return `剩余 ${d} 天`
})

const showDot = computed(() => props.dot && tone.value !== 'mute')
</script>

<style scoped>
.days {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 22px;
  padding: 0 9px;
  border-radius: var(--r-full);
  font-size: var(--fs-11);
  font-weight: var(--fw-semibold);
  line-height: 1;
  white-space: nowrap;
  border: 1px solid transparent;
}

.dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: currentColor;
  flex: none;
}

.tone-ok {
  background: var(--glass-bg-2);
  border-color: var(--line);
  color: var(--ink-2);
}

.tone-warn {
  background: var(--warn-soft);
  border-color: color-mix(in srgb, var(--warn) 30%, transparent);
  color: var(--warn);
}

.tone-bad {
  background: var(--bad-soft);
  border-color: color-mix(in srgb, var(--bad) 30%, transparent);
  color: var(--bad);
}

.tone-mute {
  background: var(--mute-soft);
  color: var(--ink-3);
}

.flag {
  padding-left: 5px;
  margin-left: 1px;
  border-left: 1px solid color-mix(in srgb, currentColor 34%, transparent);
  font-size: var(--fs-10);
  letter-spacing: var(--ls-wide);
}
</style>

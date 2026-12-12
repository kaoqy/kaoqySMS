<template>
  <div
    class="cd"
    :class="`tone-${tone}`"
    :style="{ width: `${size}px`, height: `${size}px` }"
    role="timer"
    :aria-label="`支付剩余 ${label}`"
  >
    <svg :width="size" :height="size" :viewBox="`0 0 ${size} ${size}`" aria-hidden="true">
      <circle class="track" :cx="size / 2" :cy="size / 2" :r="r" fill="none" :stroke-width="stroke" />
      <circle
        class="bar"
        :cx="size / 2"
        :cy="size / 2"
        :r="r"
        fill="none"
        :stroke-width="stroke"
        stroke-linecap="round"
        :stroke-dasharray="circumference"
        :stroke-dashoffset="offset"
        :transform="`rotate(-90 ${size / 2} ${size / 2})`"
      />
    </svg>
    <div class="center">
      <strong class="mono" :style="{ fontSize: `${Math.round(size * 0.17)}px` }">{{ label }}</strong>
      <span class="cap" :style="{ fontSize: `${Math.max(9, Math.round(size * 0.075))}px` }">
        {{ caption }}
      </span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { mmss } from '@/utils/time'

const props = withDefaults(
  defineProps<{ to: string | null; size?: number; stroke?: number }>(),
  { size: 132, stroke: 8 },
)

const now = ref(Date.now())
const total = ref(900)
let timer: number | undefined

const left = computed(() => {
  if (!props.to) return 0
  const target = new Date(props.to).getTime()
  if (Number.isNaN(target)) return 0
  return Math.max(0, Math.floor((target - now.value) / 1000))
})

const hasDeadline = computed(() => {
  if (!props.to) return false
  return !Number.isNaN(new Date(props.to).getTime())
})

const expired = computed(() => hasDeadline.value && left.value <= 0)
const progress = computed(() => {
  if (!hasDeadline.value) return 1
  return total.value <= 0 ? 0 : Math.min(1, left.value / total.value)
})
const tone = computed(() => {
  if (!hasDeadline.value) return 'mute'
  if (expired.value) return 'bad'
  if (left.value <= 60) return 'bad'
  if (left.value <= 180) return 'warn'
  return 'brand'
})

const r = computed(() => (props.size - props.stroke) / 2)
const circumference = computed(() => 2 * Math.PI * r.value)
const offset = computed(() => circumference.value * (1 - progress.value))
const label = computed(() => {
  if (!hasDeadline.value) return '--:--'
  return expired.value ? '00:00' : mmss(left.value)
})
const caption = computed(() => {
  if (!hasDeadline.value) return '无期限'
  return expired.value ? '已过期' : '支付剩余'
})

function resetTotal() {
  total.value = Math.max(1, left.value)
}

watch(
  () => props.to,
  () => {
    now.value = Date.now()
    resetTotal()
  },
)

onMounted(() => {
  resetTotal()
  timer = window.setInterval(() => {
    now.value = Date.now()
  }, 1000)
})

onUnmounted(() => {
  if (timer) window.clearInterval(timer)
})
</script>

<style scoped>
.cd {
  position: relative;
  flex: none;
  display: grid;
  place-items: center;
}

.track {
  stroke: var(--line);
}

.bar {
  stroke: var(--acc-1);
  transition:
    stroke-dashoffset 200ms linear,
    stroke 200ms linear;
}

.tone-warn .bar {
  stroke: var(--warn);
}

.tone-bad .bar {
  stroke: var(--bad);
}

.tone-mute .bar {
  stroke: var(--ink-3);
}

.center {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 3px;
}

.center strong {
  font-weight: var(--fw-bold);
  letter-spacing: var(--ls-tight);
  color: var(--ink-1);
}

.tone-bad .center strong {
  color: var(--bad);
}

.tone-warn .center strong {
  color: var(--warn);
}

.cap {
  color: var(--ink-3);
  letter-spacing: var(--ls-wide);
}
</style>

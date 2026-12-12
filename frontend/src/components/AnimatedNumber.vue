<template>
  <span>{{ text }}</span>
</template>

<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'

const props = withDefaults(
  defineProps<{ value: number; duration?: number; decimals?: number }>(),
  { duration: 560, decimals: 0 },
)

const display = ref(props.value)
let raf = 0

const reduced =
  typeof window !== 'undefined' &&
  typeof window.matchMedia === 'function' &&
  window.matchMedia('(prefers-reduced-motion: reduce)').matches

function animate(from: number, to: number) {
  if (reduced || from === to) {
    display.value = to
    return
  }
  if (raf) cancelAnimationFrame(raf)
  const start = performance.now()
  const step = (now: number) => {
    const p = Math.min(1, (now - start) / props.duration)
    const eased = 1 - Math.pow(1 - p, 3)
    display.value = from + (to - from) * eased
    if (p < 1) raf = requestAnimationFrame(step)
    else display.value = to
  }
  raf = requestAnimationFrame(step)
}

watch(
  () => props.value,
  (to, from) => animate(from, to),
)

onUnmounted(() => {
  if (raf) cancelAnimationFrame(raf)
})

const text = computed(() => {
  const v = display.value
  if (props.decimals > 0) return v.toFixed(props.decimals)
  return Math.round(v).toLocaleString('zh-CN')
})
</script>

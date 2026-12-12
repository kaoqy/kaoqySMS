<template>
  <span class="mono" :class="{ danger: left <= 60 }">{{ label }}</span>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { mmss } from '@/utils/time'

const props = defineProps<{ to: string | null }>()
const now = ref(Date.now())
let timer: number | undefined

const left = computed(() => {
  if (!props.to) return 0
  const target = new Date(props.to).getTime()
  if (Number.isNaN(target)) return 0
  return Math.max(0, Math.floor((target - now.value) / 1000))
})

const label = computed(() => {
  if (!props.to) return '--:--'
  if (left.value <= 0) return '已过期'
  return mmss(left.value)
})

onMounted(() => {
  timer = window.setInterval(() => {
    now.value = Date.now()
  }, 1000)
})

onUnmounted(() => {
  if (timer) window.clearInterval(timer)
})
</script>

<style scoped>
.danger {
  color: var(--bad);
}
</style>

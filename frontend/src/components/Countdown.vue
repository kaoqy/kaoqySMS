<template>
  <span class="mono" :class="{ danger: left <= 60 }">{{ label }}</span>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'

const props = defineProps<{ to: string | null }>()
const now = ref(Date.now())
let timer: number | undefined

onMounted(() => { timer = window.setInterval(() => { now.value = Date.now() }, 1000) })
onUnmounted(() => { if (timer) window.clearInterval(timer) })

const left = computed(() => {
  if (!props.to) return 0
  return Math.max(0, Math.floor((new Date(props.to).getTime() - now.value) / 1000))
})

const label = computed(() => {
  if (!props.to) return '--:--'
  const m = Math.floor(left.value / 60)
  const s = left.value % 60
  if (left.value <= 0) return '已过期'
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
})
</script>

<style scoped>
.danger { color: #dc2626; }
</style>

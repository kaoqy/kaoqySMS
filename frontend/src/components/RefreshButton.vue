<template>
  <n-button :loading="loading" :disabled="cooldown > 0" size="small" @click="trigger">
    {{ cooldown > 0 ? `${cooldown}s` : '刷新' }}
  </n-button>
</template>

<script setup lang="ts">
import { onUnmounted, ref } from 'vue'
import { NButton } from 'naive-ui'

const emit = defineEmits<{ (e: 'refresh'): void }>()
const props = withDefaults(defineProps<{ cooldownSeconds?: number }>(), { cooldownSeconds: 5 })

const loading = ref(false)
const cooldown = ref(0)
let timer: number | undefined

function tick() {
  if (cooldown.value <= 0) {
    if (timer) window.clearInterval(timer)
    timer = undefined
    return
  }
  cooldown.value -= 1
}

async function trigger() {
  if (loading.value || cooldown.value > 0) return
  loading.value = true
  try {
    emit('refresh')
  } finally {
    window.setTimeout(() => { loading.value = false }, 300)
    cooldown.value = props.cooldownSeconds
    if (!timer) timer = window.setInterval(tick, 1000)
  }
}

onUnmounted(() => { if (timer) window.clearInterval(timer) })
</script>

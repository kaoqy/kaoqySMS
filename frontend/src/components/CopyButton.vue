<template>
  <button
    type="button"
    class="btn"
    :class="[`btn-${variant}`, size === 'sm' ? 'btn-sm' : '', { 'btn-block': block }]"
    :aria-label="`复制${label}`"
    @click.stop="run"
  >
    <Icon :name="copied ? 'check' : 'copy'" :size="size === 'sm' ? 13 : 14" />
    <span>{{ copied ? '已复制' : label }}</span>
    <span class="sr-only" aria-live="polite">{{ copied ? '已复制到剪贴板' : '' }}</span>
  </button>
</template>

<script setup lang="ts">
import { onUnmounted, ref } from 'vue'
import Icon from './Icon.vue'
import { copyText } from '@/utils/clipboard'

const props = withDefaults(
  defineProps<{
    text: string
    label?: string
    variant?: 'primary' | 'outline' | 'ghost' | 'danger'
    size?: 'sm' | 'md'
    block?: boolean
  }>(),
  { label: '复制', variant: 'ghost', size: 'sm' },
)

const copied = ref(false)
let timer: number | undefined

async function run() {
  const ok = await copyText(props.text)
  if (!ok) return
  copied.value = true
  if (timer) window.clearTimeout(timer)
  timer = window.setTimeout(() => {
    copied.value = false
  }, 1400)
}

onUnmounted(() => {
  if (timer) window.clearTimeout(timer)
})
</script>

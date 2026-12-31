<template>
  <button
    type="button"
    class="btn"
    :class="[`btn-${variant}`, size === 'sm' ? 'btn-sm' : '', { 'btn-block': block }]"
    :aria-label="label"
    :disabled="!text || copying"
    @click.stop="run"
  >
    <Icon :name="copied ? 'check' : failed ? 'alert' : 'copy'" :size="size === 'sm' ? 13 : 14" />
    <span>{{ copied ? '已复制' : failed ? '复制失败' : label }}</span>
    <span class="sr-only" aria-live="polite">{{ copied ? '已复制到剪贴板' : failed ? '复制失败，请手动复制' : '' }}</span>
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

const copying = ref(false)
const copied = ref(false)
const failed = ref(false)
let timer: number | undefined
let mounted = true

async function run() {
  if (!props.text || copying.value) return
  copying.value = true
  const ok = await copyText(props.text).finally(() => { copying.value = false })
  if (!mounted) return
  copied.value = ok
  failed.value = !ok
  window.clearTimeout(timer)
  timer = window.setTimeout(() => { copied.value = false; failed.value = false }, 1800)
}

onUnmounted(() => { mounted = false; window.clearTimeout(timer) })
</script>

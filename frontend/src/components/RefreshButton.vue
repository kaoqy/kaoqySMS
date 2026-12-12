<template>
  <button type="button" class="btn btn-outline btn-sm refresh" :disabled="busy"
    :aria-busy="loading || undefined" @click="trigger">
    <span v-if="loading" class="spin" aria-hidden="true" />
    <Icon v-else :name="seconds ? 'clock' : 'refresh'" :size="15" />
    <span>{{ loading ? '刷新中' : seconds ? `${seconds} 秒后可刷新` : label }}</span>
  </button>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import Icon from './Icon.vue'
import { useClock } from '@/utils/useClock'
import { cooldownSeconds, refreshDeadline } from '@/utils/refresh'

const props = withDefaults(defineProps<{
  cooldownSeconds?: number
  waitSeconds?: number
  loading?: boolean
  disabled?: boolean
  label?: string
}>(), { cooldownSeconds: 5, label: '刷新' })
const emit = defineEmits<{ (e: 'refresh'): void }>()
const now = useClock()
const localDeadline = ref(0)
const seconds = computed(() => props.waitSeconds ?? cooldownSeconds(localDeadline.value, now.value))
const busy = computed(() => props.loading || props.disabled || seconds.value > 0)
function trigger() {
  if (busy.value) return
  if (props.waitSeconds === undefined) localDeadline.value = refreshDeadline(0, props.cooldownSeconds, Date.now())
  emit('refresh')
}
</script>

<style scoped>
.refresh { flex: none; min-width: 87px; font-variant-numeric: tabular-nums; }
.refresh:disabled { opacity: .82; }
</style>

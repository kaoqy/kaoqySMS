<template>
  <span class="mono payment-count" :class="{ danger: left !== null && left <= 60 }">{{ label }}</span>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { mmss } from '@/utils/time'
import { secondsBeforeExpiry } from '@/utils/expiry'
import { useClock } from '@/utils/useClock'

const props = defineProps<{ to: string | null }>()
const now = useClock()
const left = computed(() => secondsBeforeExpiry(props.to, now.value))
const label = computed(() => left.value === null ? '截止时间未知' : left.value === 0 ? '已过期' : mmss(left.value))
</script>

<style scoped>
.payment-count { font-weight: 650; }
.danger { color: var(--bad); }
</style>

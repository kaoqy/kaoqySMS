<template>
  <button
    type="button"
    class="btn btn-outline btn-sm refresh"
    :disabled="busy"
    :aria-label="busy ? '冷却中' : '刷新数据'"
    @click="trigger"
  >
    <span v-if="cooldown > 0" class="ring" aria-hidden="true">
      <svg width="16" height="16" viewBox="0 0 16 16">
        <circle class="track" cx="8" cy="8" r="6.4" fill="none" stroke-width="2" />
        <circle
          class="bar"
          cx="8"
          cy="8"
          r="6.4"
          fill="none"
          stroke-width="2"
          stroke-linecap="round"
          :stroke-dasharray="CIRC"
          :stroke-dashoffset="CIRC * (1 - cooldown / total)"
          transform="rotate(-90 8 8)"
        />
      </svg>
    </span>
    <span v-else class="spin-wrap">
      <span v-if="loading" class="spin" aria-hidden="true" />
      <Icon v-else name="refresh" :size="13" />
    </span>
    <span class="mono">{{ cooldown > 0 ? `${cooldown}s` : label }}</span>
  </button>
</template>

<script setup lang="ts">
import { computed, onUnmounted, ref } from 'vue'
import Icon from './Icon.vue'

const props = withDefaults(
  defineProps<{ cooldownSeconds?: number; loading?: boolean; label?: string }>(),
  { cooldownSeconds: 5, label: '刷新' },
)

const emit = defineEmits<{ (e: 'refresh'): void }>()

const CIRC = 2 * Math.PI * 6.4
const cooldown = ref(0)
const total = computed(() => Math.max(1, props.cooldownSeconds))
const busy = computed(() => props.loading === true || cooldown.value > 0)
let timer: number | undefined

function start() {
  cooldown.value = props.cooldownSeconds
  if (timer) window.clearInterval(timer)
  timer = window.setInterval(() => {
    cooldown.value = Math.max(0, cooldown.value - 1)
    if (cooldown.value === 0 && timer) {
      window.clearInterval(timer)
      timer = undefined
    }
  }, 1000)
}

function trigger() {
  if (busy.value) return
  start()
  emit('refresh')
}

onUnmounted(() => {
  if (timer) window.clearInterval(timer)
})
</script>

<style scoped>
.refresh {
  min-width: 84px;
}

.ring,
.spin-wrap {
  display: grid;
  place-items: center;
  width: 16px;
  height: 16px;
  flex: none;
}

.track {
  stroke: var(--line-strong);
}

.bar {
  stroke: var(--acc-1);
  transition: stroke-dashoffset 200ms linear;
}

.refresh:disabled {
  opacity: 0.75;
}
</style>

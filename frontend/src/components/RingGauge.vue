<template>
  <div class="ring" :class="`tone-${tone}`" :style="{ width: `${size}px`, height: `${size}px` }">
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
    <span class="center"><slot /></span>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { Tone } from '@/utils/labels'

const props = withDefaults(
  defineProps<{ value: number; size?: number; stroke?: number; tone?: Tone }>(),
  { size: 48, stroke: 4, tone: 'brand' },
)

const r = computed(() => (props.size - props.stroke) / 2)
const circumference = computed(() => 2 * Math.PI * r.value)
const offset = computed(() => circumference.value * (1 - Math.min(1, Math.max(0, props.value))))
</script>

<style scoped>
.ring {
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
  transition: stroke-dashoffset var(--t-slow);
}

.tone-ok .bar {
  stroke: var(--ok);
}

.tone-warn .bar {
  stroke: var(--warn);
}

.tone-bad .bar {
  stroke: var(--bad);
}

.tone-info .bar {
  stroke: var(--info);
}

.tone-mute .bar {
  stroke: var(--ink-3);
}

.center {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  line-height: 1;
  color: var(--ink-2);
}
</style>

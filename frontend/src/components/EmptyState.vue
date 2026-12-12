<template>
  <div class="empty">
    <div class="art" aria-hidden="true">
      <svg viewBox="0 0 120 120" class="art-bg">
        <circle
          cx="60"
          cy="60"
          r="46"
          fill="none"
          stroke="currentColor"
          stroke-opacity="0.14"
          stroke-dasharray="3 7"
        />
        <circle cx="60" cy="60" r="33" fill="currentColor" fill-opacity="0.05" />
        <circle cx="99" cy="33" r="2.5" fill="currentColor" fill-opacity="0.35" />
        <circle cx="20" cy="80" r="2" fill="currentColor" fill-opacity="0.25" />
        <path
          d="M15 45c6-11 15-17 26-19"
          fill="none"
          stroke="currentColor"
          stroke-opacity="0.2"
          stroke-linecap="round"
        />
        <path
          d="M99 84c-4 9-11 14-20 16"
          fill="none"
          stroke="currentColor"
          stroke-opacity="0.2"
          stroke-linecap="round"
        />
      </svg>
      <div class="art-core">
        <Icon :name="icon" :size="26" />
      </div>
    </div>
    <h3>{{ title }}</h3>
    <p v-if="hint">{{ hint }}</p>
    <div v-if="$slots.action" class="action">
      <slot name="action" />
    </div>
  </div>
</template>

<script setup lang="ts">
import Icon from './Icon.vue'
import type { IconName } from './icons'

withDefaults(
  defineProps<{ title: string; hint?: string; icon?: IconName }>(),
  { icon: 'inbox', hint: '' },
)
</script>

<style scoped>
.empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  padding: 48px 20px 52px;
  border: 1px dashed var(--line-2);
  border-radius: var(--r-lg);
  background: var(--panel-2);
  color: var(--text-dim);
}

.art {
  position: relative;
  width: 120px;
  height: 120px;
  margin-bottom: 14px;
  color: var(--brand);
}

.art-bg {
  width: 120px;
  height: 120px;
}

.art-core {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
}

.art-core :deep(svg) {
  padding: 13px;
  box-sizing: content-box;
  border-radius: 50%;
  background: var(--grad-soft);
  border: 1px solid var(--line);
  color: var(--brand);
}

h3 {
  font-size: 14.5px;
  font-weight: 700;
  color: var(--text);
  letter-spacing: -0.01em;
}

p {
  margin-top: 6px;
  max-width: 380px;
  font-size: 12.5px;
  line-height: 1.65;
  color: var(--text-faint);
}

.action {
  margin-top: 16px;
}
</style>

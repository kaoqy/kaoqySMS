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
          stroke-opacity="0.16"
          stroke-dasharray="2 8"
        />
        <circle cx="60" cy="60" r="34" fill="currentColor" fill-opacity="0.05" />
        <circle cx="99" cy="33" r="2" fill="currentColor" fill-opacity="0.4" />
        <circle cx="20" cy="80" r="1.6" fill="currentColor" fill-opacity="0.3" />
        <circle cx="76" cy="14" r="1.4" fill="currentColor" fill-opacity="0.25" />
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
        <Icon :name="icon" :size="24" />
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

withDefaults(defineProps<{ title: string; hint?: string; icon?: IconName }>(), {
  icon: 'inbox',
  hint: '',
})
</script>

<style scoped>
.empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  padding: var(--sp-9) var(--sp-5) var(--sp-8);
  border: 1px dashed var(--line-strong);
  border-radius: var(--r-lg);
  background: var(--glass-bg-2);
  color: var(--ink-2);
}

.art {
  position: relative;
  width: 110px;
  height: 110px;
  margin-bottom: var(--sp-3);
  color: var(--acc-1);
}

.art-bg {
  width: 110px;
  height: 110px;
}

.art-core {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
}

.art-core :deep(svg) {
  padding: 12px;
  box-sizing: content-box;
  border-radius: 50%;
  background: var(--acc-soft);
  border: 1px solid var(--acc-line);
  color: var(--acc);
}

h3 {
  font-size: var(--fs-14);
  font-weight: var(--fw-bold);
  color: var(--ink-1);
  letter-spacing: var(--ls-tight);
}

p {
  margin-top: 6px;
  max-width: 400px;
  font-size: var(--fs-12);
  line-height: var(--lh-base);
  color: var(--ink-3);
}

.action {
  margin-top: var(--sp-4);
}
</style>

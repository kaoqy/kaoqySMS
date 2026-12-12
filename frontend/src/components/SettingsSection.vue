<template>
  <section class="sec">
    <header class="sec-head">
      <div class="ico" aria-hidden="true">
        <Icon :name="icon" :size="16" />
      </div>
      <div class="titles">
        <h2>{{ title }}</h2>
        <p v-if="desc">{{ desc }}</p>
      </div>
      <div v-if="$slots.actions" class="actions">
        <slot name="actions" />
      </div>
    </header>
    <div class="sec-body">
      <slot />
    </div>
  </section>
</template>

<script setup lang="ts">
import Icon from './Icon.vue'
import type { IconName } from './icons'

withDefaults(defineProps<{ icon: IconName; title: string; desc?: string }>(), { desc: '' })
</script>

<style scoped>
.sec {
  position: relative;
  background: var(--glass-bg);
  backdrop-filter: blur(var(--blur-md));
  -webkit-backdrop-filter: blur(var(--blur-md));
  border: 1px solid var(--line);
  border-radius: var(--r-lg);
  box-shadow: var(--sh-1);
  overflow: hidden;
}

.sec-head {
  display: flex;
  align-items: flex-start;
  gap: var(--sp-3);
  padding: 14px 16px;
  border-bottom: 1px solid var(--line);
  background: var(--glass-bg-2);
}

.ico {
  width: 28px;
  height: 28px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: var(--r-xs);
  background: var(--acc-soft);
  color: var(--acc);
}

.titles {
  min-width: 0;
  flex: 1;
}

h2 {
  font-size: var(--fs-13);
  font-weight: var(--fw-bold);
  letter-spacing: var(--ls-tight);
  color: var(--ink-1);
}

p {
  margin-top: 2px;
  font-size: var(--fs-11);
  color: var(--ink-3);
  line-height: var(--lh-snug);
}

.actions {
  flex: none;
  display: flex;
  align-items: center;
  gap: var(--sp-2);
}

.sec-body {
  padding: var(--sp-4);
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
}
</style>

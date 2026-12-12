<template>
  <section class="sec">
    <header class="sec-head">
      <div class="ico" aria-hidden="true">
        <Icon :name="icon" :size="17" />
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
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: var(--r-lg);
  box-shadow: var(--shadow-1);
  overflow: hidden;
}

.sec-head {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  padding: 16px 18px;
  border-bottom: 1px solid var(--line);
  background: var(--panel-2);
}

.ico {
  width: 32px;
  height: 32px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: 9px;
  background: var(--brand-soft);
  color: var(--brand);
  border: 1px solid rgba(99, 102, 241, 0.18);
}

.titles {
  min-width: 0;
  flex: 1;
}

h2 {
  font-size: 14px;
  font-weight: 700;
  letter-spacing: -0.01em;
}

p {
  margin-top: 2px;
  font-size: 11.5px;
  color: var(--text-faint);
  line-height: 1.5;
}

.actions {
  flex: none;
  display: flex;
  align-items: center;
  gap: 8px;
}

.sec-body {
  padding: 18px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}
</style>

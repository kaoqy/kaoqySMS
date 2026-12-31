<template>
  <section class="empty-state">
    <div class="empty-icon" aria-hidden="true"><Icon :name="icon" :size="22" /></div>
    <div class="empty-copy"><h3>{{ title }}</h3><p v-if="hint">{{ hint }}</p></div>
    <div v-if="$slots.action" class="empty-action"><slot name="action" /></div>
  </section>
</template>

<script setup lang="ts">
import Icon from './Icon.vue'
import type { IconName } from './icons'

withDefaults(defineProps<{ title: string; hint?: string; icon?: IconName }>(), { icon: 'inbox', hint: '' })
</script>

<style scoped>
.empty-state { display: flex; gap: 13px; align-items: start; flex-wrap: wrap; min-width: 0; padding: var(--card-pad); background: var(--surface); border: 1px dashed var(--line-strong); border-radius: var(--r-lg); }
.empty-icon { width: 44px; height: 44px; flex: none; display: grid; place-items: center; color: var(--acc); background: var(--acc-soft); border-radius: var(--r-full); }
.empty-copy { flex: 1 1 180px; min-width: 0; }
h3 { font-size: var(--fs-16); margin-top: 2px; }
p { color: var(--ink-3); margin-top: 4px; overflow-wrap: anywhere; font-size: var(--fs-13); }
.empty-action { flex: none; }
@media (max-width: 430px) { .empty-action { flex: 1 1 100%; margin-left: 57px; min-width: 0; } .empty-action :deep(.btn) { max-width: 100%; } }
</style>

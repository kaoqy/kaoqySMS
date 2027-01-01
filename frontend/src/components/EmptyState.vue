<template>
  <section class="empty-state">
    <div class="empty-art" aria-hidden="true"><span class="empty-ring r1" /><span class="empty-ring r2" /><span class="empty-dot d1" /><span class="empty-dot d2" /><div class="empty-icon"><Icon :name="icon" :size="22" /></div></div>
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
.empty-state {
  display: flex; gap: 15px; align-items: center; flex-wrap: wrap; min-width: 0; padding: var(--card-pad);
  background:
    radial-gradient(circle at 88% -20%, var(--acc-soft) 0, transparent 42%),
    radial-gradient(var(--line) 1px, transparent 1px) 0 0 / 18px 18px,
    var(--surface);
  border: 1px dashed var(--line-strong); border-radius: var(--r-lg);
}
.empty-art { position: relative; width: 64px; height: 64px; flex: none; display: grid; place-items: center; }
.empty-ring { position: absolute; border: 1px solid var(--acc-line); border-radius: 50%; }
.empty-ring.r1 { inset: 7px; opacity: .75; }
.empty-ring.r2 { inset: 0; opacity: .4; border-style: dashed; animation: empty-spin 24s linear infinite; }
.empty-dot { position: absolute; width: 5px; height: 5px; border-radius: 50%; background: var(--edition); }
.empty-dot.d1 { top: 3px; right: 11px; }
.empty-dot.d2 { bottom: 7px; left: 4px; background: var(--acc); }
@keyframes empty-spin { to { transform: rotate(360deg); } }
.empty-icon { position: relative; width: 42px; height: 42px; display: grid; place-items: center; color: var(--acc); background: var(--surface); border: 1px solid var(--acc-line); border-radius: var(--r-full); box-shadow: var(--sh-1); }
.empty-copy { flex: 1 1 180px; min-width: 0; }
h3 { font-size: var(--fs-16); margin-top: 2px; }
p { color: var(--ink-3); margin-top: 4px; overflow-wrap: anywhere; font-size: var(--fs-13); }
.empty-action { flex: none; }
@media (max-width: 430px) { .empty-action { flex: 1 1 100%; margin-left: 79px; min-width: 0; } .empty-action :deep(.btn) { max-width: 100%; } }
</style>

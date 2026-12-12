<template>
  <RouterLink :to="to" class="brand-mark" :aria-label="to === '/' ? 'kaoqySMS 公开号码首页' : 'kaoqySMS 管理概览'">
    <svg class="mark" width="38" height="38" viewBox="0 0 38 38" aria-hidden="true">
      <path d="M9.5 11h19v13h-9l-5.5 4v-4H9.5z" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linejoin="round" />
      <path d="M13 18h2.5l1.7-3 2.8 5.8 2-2.8H25" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round" />
    </svg>
    <span class="type">
      <strong>kaoqy<span>SMS</span></strong>
      <small v-if="sub">{{ sub }}</small>
    </span>
  </RouterLink>
</template>

<script setup lang="ts">
withDefaults(defineProps<{ to?: string; sub?: string }>(), { to: '/', sub: 'SIGNAL DESK' })
</script>

<style scoped>
.brand-mark { display: inline-flex; align-items: center; gap: 10px; min-height: 44px; min-width: 0; flex: none; }
.mark { border-radius: 8px; background: var(--logo-bg, var(--desk)); color: var(--logo-mark, var(--desk-signal)); }
.type { display: grid; gap: 3px; line-height: 1; color: var(--logo-ink, var(--ink-1)); }
strong { font-size: 1.13rem; letter-spacing: -.035em; font-weight: 770; }
strong span { font-weight: 650; }
small { font: 650 .58rem/1 var(--font-mono); letter-spacing: .15em; color: var(--logo-dim, var(--ink-3)); }
@media (max-width: 350px) { .brand-mark { gap: 7px; } .mark { width: 34px; height: 34px; } }
</style>

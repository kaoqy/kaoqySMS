<template>
  <div class="skeleton-rows" role="status" :aria-label="label" :aria-busy="true">
    <div v-for="i in rows" :key="i" class="skeleton-row" aria-hidden="true">
      <span class="skeleton skeleton-line" :class="widthFor(i, 0)" />
      <span v-if="columns > 1" class="skeleton skeleton-line" :class="widthFor(i, 1)" />
      <span v-if="columns > 2" class="skeleton skeleton-line short" />
    </div>
    <span class="sr-only">{{ label }}</span>
  </div>
</template>

<script setup lang="ts">
/** 统一骨架屏：行数/列数可配，宽度错落避免整齐得假；reduced-motion 由全局样式处理。 */
withDefaults(defineProps<{ rows?: number; columns?: number; label?: string }>(), {
  rows: 4,
  columns: 3,
  label: '正在加载…',
})

const WIDTHS = ['mid', '', 'short', 'mid', '', 'short'] as const
function widthFor(row: number, col: number): string {
  return WIDTHS[(row * 2 + col) % WIDTHS.length]
}
</script>

<style scoped>
.skeleton-rows { display: grid; gap: 9px; width: 100%; min-width: 0; }
.skeleton-row {
  display: grid;
  grid-template-columns: minmax(0, 1.2fr) minmax(0, 1fr) minmax(0, .6fr);
  align-items: center;
  gap: 16px;
  padding: 15px 16px;
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  background: var(--surface);
}
@media (max-width: 560px) {
  .skeleton-row { grid-template-columns: minmax(0, 1fr) minmax(0, .7fr); }
  .skeleton-row > :nth-child(3) { display: none; }
}
</style>

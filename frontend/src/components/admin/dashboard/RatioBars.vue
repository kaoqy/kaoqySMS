<template>
  <ul class="ratio-bars" role="list" aria-label="健康占比">
    <li v-for="bar in bars" :key="bar.key">
      <RouterLink :to="bar.to" class="ratio-bar" :aria-label="`${bar.label} ${percentText(bar.value)}，${bar.detail}，查看详情`">
        <span class="ratio-bar-head">
          <span class="ratio-bar-label">{{ bar.label }}</span>
          <strong class="mono">{{ percentText(bar.value) }}</strong>
        </span>
        <span
          class="ratio-track"
          role="progressbar"
          :aria-label="bar.label"
          :aria-valuemin="0"
          :aria-valuemax="100"
          :aria-valuenow="bar.value === null ? undefined : Math.round(bar.value * 100)"
          :aria-valuetext="bar.value === null ? '暂无数据' : `${percentText(bar.value)}，${bar.detail}`"
        >
          <span v-if="bar.value !== null" class="ratio-fill" :class="tone(bar.value)" :style="{ width: `${bar.value * 100}%` }" />
        </span>
        <span class="ratio-bar-detail faint">{{ bar.value === null ? '暂无数据 · ' : '' }}{{ bar.detail }}</span>
      </RouterLink>
    </li>
  </ul>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import { percentText, ratioBars, type DashboardStatsLike } from '@/utils/dashboardHealth'

const props = defineProps<{ stats: DashboardStatsLike | null }>()
const bars = computed(() => ratioBars(props.stats))
// 颜色仅辅助：百分比文字 + 明细始终可见，不只靠颜色传达。
function tone(value: number) {
  return value >= 0.9 ? 'good' : value >= 0.7 ? 'mid' : 'low'
}
</script>

<style scoped>
.ratio-bars {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 0;
  margin: 0; padding: 0; list-style: none;
  border-top: 1px solid var(--line);
}
.ratio-bars li { min-width: 0; }
.ratio-bars li + li { border-left: 1px solid var(--line); }
.ratio-bar {
  display: grid; gap: 6px;
  min-height: 44px;
  padding: 12px clamp(12px, 2vw, 20px);
  color: var(--ink-1);
}
.ratio-bar:hover .ratio-bar-label { text-decoration: underline; text-underline-offset: 3px; }
.ratio-bar-head { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; }
.ratio-bar-label { color: var(--ink-2); font-weight: 600; }
.ratio-track {
  display: block; height: 8px; border-radius: 999px;
  background: var(--muted-surface-2, var(--line));
  overflow: hidden;
}
.ratio-fill { display: block; height: 100%; border-radius: inherit; background: var(--acc); }
.ratio-fill.good { background: var(--ok); }
.ratio-fill.mid { background: var(--warn); }
.ratio-fill.low { background: var(--bad, var(--warn)); }
.ratio-bar-detail { font-size: var(--fs-12, 12px); overflow-wrap: anywhere; }
@media (max-width: 760px) {
  .ratio-bars { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .ratio-bars li:nth-child(odd) { border-left: 0; }
  .ratio-bars li:nth-child(n + 3) { border-top: 1px solid var(--line); }
}
</style>

<template>
  <section v-if="points.length" class="trend" aria-labelledby="desk-trend-title">
    <header class="trend-head">
      <div>
        <h3 id="desk-trend-title">近 14 天趋势</h3>
        <p class="faint trend-note">上海自然日 · 柱为短信入库，线为已支付订单，共用纵轴。</p>
      </div>
      <ul class="trend-totals" aria-label="14 天合计">
        <li><span class="swatch sms" aria-hidden="true" />短信 <strong class="mono">{{ formatInt(totals.sms) }}</strong></li>
        <li><span class="swatch orders" aria-hidden="true" />已支付 <strong class="mono">{{ formatInt(totals.ordersPaid) }}</strong></li>
        <li>新用户 <strong class="mono">{{ formatInt(totals.siteUsers) }}</strong></li>
        <li>兑换 <strong class="mono">{{ formatInt(totals.redemptions) }}</strong></li>
      </ul>
    </header>
    <svg
      class="trend-svg"
      :viewBox="`0 0 ${geo.width} ${geo.height}`"
      role="img"
      :aria-label="`近14天短信与已支付订单趋势：短信合计 ${totals.sms} 条，单日最高 ${totals.peakSms} 条，已支付订单合计 ${totals.ordersPaid} 笔。详细数值见下方数据表。`"
      preserveAspectRatio="none"
    >
      <g class="grid">
        <template v-for="tick in geo.ticks" :key="tick">
          <line :x1="geo.padLeft" :x2="geo.width - geo.padRight" :y1="yFor(tick)" :y2="yFor(tick)" />
          <text :x="geo.padLeft - 6" :y="yFor(tick) + 4" text-anchor="end" class="tick mono">{{ tick }}</text>
        </template>
      </g>
      <rect
        v-for="bar in geo.bars" :key="`b-${bar.day}`"
        class="bar" :x="bar.x" :y="bar.y" :width="bar.w" :height="bar.h" rx="2"
      >
        <title>{{ bar.day }} · 短信 {{ bar.value }} 条</title>
      </rect>
      <polyline v-if="geo.dots.length > 1" class="line" :points="geo.linePoints" fill="none" />
      <circle
        v-for="dot in geo.dots" :key="`d-${dot.day}`"
        class="dot" :cx="dot.cx" :cy="dot.cy" r="3"
      >
        <title>{{ dot.day }} · 已支付 {{ dot.value }} 笔</title>
      </circle>
      <text
        v-for="i in geo.labelIndexes" :key="`l-${i}`"
        class="tick mono" text-anchor="middle"
        :x="geo.bars[i].x + geo.bars[i].w / 2" :y="geo.height - 6"
      >{{ shortDay(points[i].day) }}</text>
    </svg>
    <details class="trend-data">
      <summary>查看每日数据</summary>
      <div class="trend-table-wrap">
        <table>
          <thead>
            <tr><th scope="col">日期</th><th scope="col">短信</th><th scope="col">已支付</th><th scope="col">新用户</th><th scope="col">兑换</th></tr>
          </thead>
          <tbody>
            <tr v-for="p in points" :key="p.day">
              <th scope="row" class="mono">{{ p.day }}</th>
              <td class="mono">{{ p.sms }}</td>
              <td class="mono">{{ p.ordersPaid }}</td>
              <td class="mono">{{ p.siteUsers }}</td>
              <td class="mono">{{ p.redemptions }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </details>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { Stats } from '@/api/types'
import { formatInt } from '@/utils/format'
import { chartGeometry, normalizeTrend, shortDay, trendTotals } from '@/utils/trendChart'

const props = defineProps<{ stats: Stats | null }>()
const points = computed(() => normalizeTrend(props.stats?.trend_14d))
const totals = computed(() => trendTotals(points.value))
const geo = computed(() => chartGeometry(points.value))

function yFor(value: number): number {
  const g = geo.value
  const innerH = g.height - g.padTop - g.padBottom
  return g.padTop + innerH - (innerH * value) / g.ceil
}
</script>

<style scoped>
.trend { border-top: 1px solid var(--line); padding: 14px clamp(14px, 2vw, 22px) 10px; }
.trend-head {
  display: flex; flex-wrap: wrap; align-items: flex-start; justify-content: space-between; gap: 6px 18px;
}
.trend-head h3 { font-size: var(--fs-14, 14px); }
.trend-note { font-size: var(--fs-12, 12px); margin-top: 2px; }
.trend-totals {
  display: flex; flex-wrap: wrap; gap: 4px 16px; margin: 0; padding: 0; list-style: none;
  font-size: var(--fs-12, 12px); color: var(--ink-2);
}
.swatch { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-inline-end: 5px; vertical-align: -1px; }
.swatch.sms { background: var(--acc); }
.swatch.orders { background: var(--warn); border-radius: 50%; }
.trend-svg { display: block; width: 100%; height: clamp(150px, 26vw, 220px); margin-top: 8px; }
.grid line { stroke: var(--line); stroke-width: 1; }
.tick { fill: var(--ink-3); font-size: 11px; }
.bar { fill: var(--acc); opacity: .82; }
.bar:hover { opacity: 1; }
.line { stroke: var(--warn); stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; }
.dot { fill: var(--surface); stroke: var(--warn); stroke-width: 2; }
.trend-data summary {
  cursor: pointer; width: fit-content; min-height: 40px; align-content: center;
  color: var(--acc); font-size: var(--fs-13, 13px);
}
.trend-table-wrap { overflow-x: auto; }
.trend-data table { border-collapse: collapse; font-size: var(--fs-12, 12px); min-width: 420px; }
.trend-data th, .trend-data td { padding: 5px 12px 5px 0; text-align: end; border-top: 1px solid var(--line); }
.trend-data th:first-child { text-align: start; font-weight: 600; }
@media (pointer: coarse) { .trend-data summary { min-height: 44px; } }
</style>

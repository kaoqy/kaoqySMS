<template>
  <!-- stats 未加载（null）时不渲染，避免误报「系统正常」 -->
  <div v-if="stats" class="health-alerts" :class="{ ok: !alerts.length }">
    <template v-if="alerts.length">
      <span class="health-alerts-title" role="alert">
        <Icon name="alert" :size="16" /> 健康告警（{{ alerts.length }} 项待处理）
      </span>
      <nav class="health-alerts-list" aria-label="健康告警，点击前往处理">
        <RouterLink
          v-for="alert in alerts"
          :key="alert.key"
          :to="alert.to"
          class="health-alert"
          :class="alert.level"
          :aria-label="`${alert.count} ${alert.label}，前往处理`"
        >
          <strong class="mono">{{ formatInt(alert.count) }}</strong>
          <span>{{ alert.label }}</span>
          <Icon name="arrowRight" :size="14" class="health-alert-arrow" />
        </RouterLink>
      </nav>
    </template>
    <p v-else class="health-ok" role="status">
      <Icon name="checkCircle" :size="16" /> 系统正常：无待重登 / 封禁账号，无 7 天内到期或待真实续费号码。
    </p>
    <p v-if="score !== null" class="health-score">
      健康分 <strong class="mono">{{ score }}</strong><span class="faint"> / 100 · {{ grade }}</span>
    </p>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import Icon from '@/components/Icon.vue'
import { formatInt } from '@/utils/format'
import { healthAlerts, healthGrade, healthScore, type DashboardStatsLike } from '@/utils/dashboardHealth'

const props = defineProps<{ stats: DashboardStatsLike | null }>()
const alerts = computed(() => healthAlerts(props.stats))
const score = computed(() => healthScore(props.stats))
const grade = computed(() => healthGrade(score.value))
</script>

<style scoped>
.health-alerts {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 14px;
  padding: 10px clamp(14px, 2vw, 22px);
  border: 1px solid var(--warn);
  border-radius: var(--r-lg, 12px);
  background: var(--warn-soft);
  min-width: 0;
}
.health-alerts.ok { border-color: var(--line); background: var(--ok-soft); }
.health-alerts-title {
  display: inline-flex; align-items: center; gap: 6px;
  font-weight: 700; color: var(--warn);
}
.health-alerts-list { display: flex; flex-wrap: wrap; gap: 8px; min-width: 0; }
.health-alert {
  display: inline-flex; align-items: center; gap: 6px;
  min-height: 44px; padding: 6px 12px;
  border: 1px solid var(--line-strong); border-radius: 999px;
  background: var(--surface); color: var(--ink-1); font-weight: 600;
  overflow-wrap: anywhere;
}
.health-alert.bad { border-color: var(--bad, var(--warn)); color: var(--bad, var(--warn)); }
.health-alert:hover span { text-decoration: underline; text-underline-offset: 3px; }
.health-alert-arrow { flex: none; }
.health-ok {
  display: inline-flex; align-items: center; gap: 6px; margin: 0;
  color: var(--ok); font-weight: 600; overflow-wrap: anywhere;
}
.health-score { margin: 0 0 0 auto; white-space: nowrap; }
.health-score strong { font-size: var(--fs-20, 20px); }
@media (max-width: 535px) { .health-score { margin-left: 0; } }
</style>

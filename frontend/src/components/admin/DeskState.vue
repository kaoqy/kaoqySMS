<template>
  <div
    class="desk-state"
    :class="{ error: kind === 'error' }"
    :role="kind === 'error' ? 'alert' : 'status'"
  >
    <span v-if="kind === 'loading'" class="state-spinner" aria-hidden="true" />
    <Icon v-else :name="kind === 'error' ? 'alert' : icon" :size="19" class="state-icon" />
    <div class="state-copy">
      <p class="state-title">{{ title }}</p>
      <p v-if="hint" class="state-hint">{{ hint }}</p>
    </div>
    <div v-if="$slots.action" class="state-action">
      <slot name="action" />
    </div>
  </div>
</template>

<script setup lang="ts">
import Icon from '@/components/Icon.vue'
import type { IconName } from '@/components/icons'

withDefaults(defineProps<{
  kind?: 'empty' | 'loading' | 'error'
  icon?: IconName
  title: string
  hint?: string
}>(), { kind: 'empty', icon: 'inbox' })
</script>

<style scoped>
.desk-state {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  gap: 8px 12px;
  min-width: 0;
  padding: clamp(14px, 3vw, 24px);
  color: var(--ink-1);
}

.desk-state.error {
  color: var(--bad);
}

.state-spinner {
  flex: none; width: 18px; height: 18px; margin-top: 2px; border-radius: 50%;
  border: 2px solid var(--line-strong); border-top-color: var(--acc);
  animation: state-spin .75s linear infinite;
}
@keyframes state-spin { to { transform: rotate(360deg); } }

.state-icon {
  flex: none;
  margin-top: 2px;
  color: var(--acc);
}

.error .state-icon { color: inherit; }

.state-copy {
  flex: 1 1 12ch;
  min-width: 0;
  overflow-wrap: anywhere;
}

.state-title { font-weight: 700; }

.state-hint {
  color: var(--ink-2);
  font-size: var(--fs-13, 13px);
  margin-top: 3px;
}

.state-action {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
</style>

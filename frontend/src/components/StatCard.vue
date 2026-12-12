<template>
  <article class="stat" :class="`tone-${tone}`">
    <div class="ico" aria-hidden="true">
      <Icon :name="icon" :size="19" />
    </div>
    <div class="body">
      <span class="label">{{ label }}</span>
      <div class="value">
        <span class="mono">
          <AnimatedNumber :value="value" />
        </span>
        <span v-if="total !== null && total !== undefined" class="total mono">/ {{ total }}</span>
        <span v-if="suffix" class="suffix">{{ suffix }}</span>
      </div>
      <span v-if="hint" class="hint">{{ hint }}</span>
    </div>
  </article>
</template>

<script setup lang="ts">
import AnimatedNumber from './AnimatedNumber.vue'
import Icon from './Icon.vue'
import type { IconName } from './icons'
import type { Tone } from '@/utils/labels'

withDefaults(
  defineProps<{
    icon: IconName
    label: string
    value: number
    total?: number | null
    suffix?: string
    hint?: string
    tone?: Tone
  }>(),
  { total: null, suffix: '', hint: '', tone: 'brand' },
)
</script>

<style scoped>
.stat {
  display: flex;
  gap: 14px;
  padding: 16px;
  border-radius: var(--r-md);
  background: var(--panel);
  border: 1px solid var(--line);
  box-shadow: var(--shadow-1);
  transition: border-color var(--t), transform var(--t);
}

.stat:hover {
  transform: translateY(-1px);
  border-color: var(--line-2);
}

.ico {
  width: 38px;
  height: 38px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: 11px;
  background: var(--brand-soft);
  color: var(--brand);
  border: 1px solid rgba(99, 102, 241, 0.18);
}

.tone-ok .ico {
  background: var(--ok-soft);
  color: var(--ok);
  border-color: rgba(52, 211, 153, 0.2);
}

.tone-warn .ico {
  background: var(--warn-soft);
  color: var(--warn);
  border-color: rgba(251, 191, 36, 0.2);
}

.tone-bad .ico {
  background: var(--bad-soft);
  color: var(--bad);
  border-color: rgba(251, 113, 133, 0.2);
}

.tone-info .ico {
  background: var(--info-soft);
  color: var(--info);
  border-color: rgba(56, 189, 248, 0.2);
}

.body {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.label {
  font-size: 11.5px;
  font-weight: 600;
  letter-spacing: 0.04em;
  color: var(--text-faint);
  text-transform: uppercase;
}

.value {
  display: flex;
  align-items: baseline;
  gap: 4px;
  font-size: 25px;
  font-weight: 700;
  letter-spacing: -0.03em;
  line-height: 1.2;
}

.total {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-faint);
}

.suffix {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-dim);
}

.hint {
  font-size: 11.5px;
  color: var(--text-faint);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>

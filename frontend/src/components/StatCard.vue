<template>
  <article class="stat" :class="`tone-${tone}`">
    <div class="head">
      <span class="ico" aria-hidden="true">
        <Icon :name="icon" :size="17" />
      </span>
      <span class="label">{{ label }}</span>
    </div>
    <div class="value">
      <span class="mono">
        <AnimatedNumber :value="value" />
      </span>
      <span v-if="total !== null && total !== undefined" class="total mono">/ {{ total }}</span>
      <span v-if="suffix" class="suffix">{{ suffix }}</span>
    </div>
    <span v-if="hint" class="hint">{{ hint }}</span>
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
  flex-direction: column;
  gap: var(--sp-2);
  padding: var(--sp-4);
  border-radius: var(--r-lg);
  background: var(--glass-bg);
  backdrop-filter: blur(var(--blur-md));
  -webkit-backdrop-filter: blur(var(--blur-md));
  border: 1px solid var(--line);
  box-shadow: var(--sh-1);
  transition:
    border-color var(--t),
    transform var(--t);
}

.stat:hover {
  transform: translateY(-1px);
  border-color: var(--acc-line);
}

.head {
  display: flex;
  align-items: center;
  gap: 8px;
}

.ico {
  width: 26px;
  height: 26px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: var(--r-xs);
  background: var(--acc-soft);
  color: var(--acc);
}

.tone-ok .ico {
  background: var(--ok-soft);
  color: var(--ok);
}

.tone-warn .ico {
  background: var(--warn-soft);
  color: var(--warn);
}

.tone-bad .ico {
  background: var(--bad-soft);
  color: var(--bad);
}

.tone-info .ico {
  background: var(--info-soft);
  color: var(--info);
}

.tone-mute .ico {
  background: var(--mute-soft);
  color: var(--ink-3);
}

.label {
  font-size: var(--fs-11);
  font-weight: var(--fw-semibold);
  letter-spacing: var(--ls-caps);
  text-transform: uppercase;
  color: var(--ink-3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.value {
  display: flex;
  align-items: baseline;
  gap: 5px;
  font-size: var(--fs-26);
  font-weight: var(--fw-bold);
  letter-spacing: var(--ls-tight);
  line-height: var(--lh-tight);
  color: var(--ink-1);
}

.total {
  font-size: var(--fs-12);
  font-weight: var(--fw-semibold);
  color: var(--ink-3);
}

.suffix {
  font-size: var(--fs-12);
  font-weight: var(--fw-semibold);
  color: var(--ink-2);
}

.hint {
  font-size: var(--fs-11);
  color: var(--ink-3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>

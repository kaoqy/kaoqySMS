<template>
  <div class="prog" :class="{ failed }">
    <div class="bars" role="img" :aria-label="`注册进度 ${label} ${done}/${REGISTER_STEPS.length}`">
      <span
        v-for="(step, i) in REGISTER_STEPS"
        :key="step"
        class="seg"
        :class="{ done: !failed && i < done, current: !failed && i === done - 1 }"
      />
    </div>
    <div class="meta">
      <span class="label">{{ label }}</span>
      <span class="count mono">{{ failed ? '失败' : `${done}/${REGISTER_STEPS.length}` }}</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { REGISTER_STEPS, registerLabel, registerProgress } from '@/utils/labels'

const props = defineProps<{ state: string }>()

const done = computed(() => registerProgress(props.state))
const failed = computed(() => done.value < 0)
const label = computed(() => registerLabel(props.state))
</script>

<style scoped>
.prog {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.bars {
  display: flex;
  gap: 3px;
  height: 4px;
}

.seg {
  flex: 1;
  border-radius: var(--r-full);
  background: var(--glass-bg-3);
  transition: background var(--t);
}

.seg.done {
  background: var(--acc-1);
}

.seg.current {
  background: var(--acc-2);
  box-shadow: 0 0 8px -1px var(--acc-1);
}

.failed .seg {
  background: var(--bad-soft);
}

.failed .seg.done {
  background: var(--bad);
}

.meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.label {
  font-size: var(--fs-11);
  color: var(--ink-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.count {
  font-size: var(--fs-11);
  color: var(--ink-3);
  flex: none;
}

.failed .label,
.failed .count {
  color: var(--bad);
}
</style>

<template>
  <span role="columnheader" :aria-sort="ariaSort(state, sortKey)" class="sort-header" :class="{ end: align === 'end' }">
    <button
      type="button"
      class="sort-button"
      :class="{ active: state.key === sortKey }"
      :aria-label="buttonLabel"
      @click="emit('toggle', sortKey)"
    >
      <span>{{ label }}</span>
      <span class="sort-arrow" aria-hidden="true">{{ arrow }}</span>
    </button>
  </span>
</template>

<script setup lang="ts" generic="K extends string">
import { computed } from 'vue'
import { ariaSort, type SortState } from '@/utils/sortRows'

const props = withDefaults(
  defineProps<{
    label: string
    sortKey: K
    state: SortState<K>
    align?: 'start' | 'end'
  }>(),
  { align: 'start' },
)
const emit = defineEmits<{ toggle: [key: K] }>()

const active = computed(() => props.state.key === props.sortKey)
const arrow = computed(() => (active.value ? (props.state.dir === 'asc' ? '↑' : '↓') : '↕'))
const buttonLabel = computed(() =>
  active.value
    ? `按${props.label}排序，当前${props.state.dir === 'asc' ? '升序' : '降序'}，点击切换`
    : `按${props.label}排序`,
)
</script>

<style scoped>
.sort-header { display: inline-flex; min-width: 0; }
.sort-header.end { justify-content: flex-end; }
.sort-button {
  display: inline-flex; align-items: center; gap: 3px;
  min-height: 40px; padding: 2px 2px; margin: -6px -2px;
  border: 0; background: none; cursor: pointer;
  font: inherit; letter-spacing: inherit; text-transform: inherit;
  color: inherit; text-align: start;
}
.sort-header.end .sort-button { text-align: end; }
.sort-button:hover { color: var(--acc); }
.sort-button.active { color: var(--acc); }
.sort-arrow { font-size: var(--fs-11, 11px); opacity: .45; }
.sort-button.active .sort-arrow { opacity: 1; }
@media (pointer: coarse) { .sort-button { min-height: var(--touch); } }
</style>

<template>
  <div class="list-sort-bar">
    <label class="sort-label" :for="selectId">排序</label>
    <select
      :id="selectId"
      class="sort-select"
      :value="state.key ?? ''"
      @change="emit('pick', ($event.target as HTMLSelectElement).value as K | '')"
    >
      <option value="">默认顺序</option>
      <option v-for="option in options" :key="option.value" :value="option.value">{{ option.label }}</option>
    </select>
    <button
      type="button"
      class="btn btn-ghost btn-sm sort-dir"
      :disabled="!state.key"
      :aria-label="state.key ? `当前${state.dir === 'asc' ? '升序' : '降序'}，点击切换方向` : '选择排序列后可切换方向'"
      @click="emit('flip')"
    >
      {{ state.dir === 'asc' ? '升序 ↑' : '降序 ↓' }}
    </button>
    <span v-if="note" class="faint sort-note">{{ note }}</span>
  </div>
</template>

<script lang="ts">
// package.json 只保证 Vue ^3.4，不用 3.5 的 useId；模块级计数保证同页多实例 id 不撞。
let nextSortBarId = 0
</script>

<script setup lang="ts" generic="K extends string">
import type { SortState } from '@/utils/sortRows'
import type { SortOption } from '@/utils/useListSort'

defineProps<{
  options: readonly SortOption<K>[]
  state: SortState<K>
  /** 排序范围标注，如「本页排序」/「已加载内排序」。 */
  note?: string
}>()
const emit = defineEmits<{ pick: [key: K | '']; flip: [] }>()
const selectId = `list-sort-${++nextSortBarId}`
</script>

<style scoped>
.list-sort-bar { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 8px; min-width: 0; }
.sort-label { color: var(--ink-3); font-size: var(--fs-12, 12px); }
.sort-select {
  min-height: 40px; max-width: 100%; padding: 4px 8px;
  border: 1px solid var(--control-line, var(--line)); border-radius: var(--r-sm, 8px);
  background: var(--surface); color: var(--ink-1); font: inherit; font-size: var(--fs-13, 13px);
}
.sort-select:focus-visible { outline: 0; border-color: var(--acc); box-shadow: var(--sh-focus); }
.sort-dir { min-height: 40px; }
.sort-note { font-size: var(--fs-12, 12px); }
@media (pointer: coarse) {
  .sort-select, .sort-dir { min-height: var(--touch); }
  .sort-select { font-size: max(16px, var(--fs-13, 13px)); }
}
</style>

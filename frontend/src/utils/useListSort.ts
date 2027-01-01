import { computed, ref, type ComputedRef, type Ref } from 'vue'
import {
  emptySort, flipSort, pickSort, sortRows, toggleSort,
  type SortAccessors, type SortDir, type SortState,
} from './sortRows'

export interface SortOption<K extends string> {
  value: K
  label: string
}

/**
 * 列表页客户端排序编排：表头点击（toggle）与移动端排序条（pick/flip）共用一份状态。
 * defaults 给每列的首次方向（时间/金额 desc、到期 asc 等），options 供排序条下拉。
 * 排序只作用于传入 sorted() 的已加载行，范围标注由页面文案负责。
 */
export function useListSort<K extends string>(defaults: Record<K, SortDir>, labels: Record<K, string>) {
  const state = ref(emptySort<K>()) as Ref<SortState<K>>
  const options = computed<SortOption<K>[]>(() =>
    (Object.keys(defaults) as K[]).map((value) => ({ value, label: labels[value] })),
  )

  function toggle(key: K) {
    state.value = toggleSort(state.value, key, defaults[key])
  }
  function pick(key: K | '') {
    state.value = pickSort(state.value, key, key ? defaults[key] : 'asc')
  }
  function flip() {
    state.value = flipSort(state.value)
  }
  function reset() {
    state.value = emptySort()
  }
  /** 对已加载行排序的 computed 工厂：const sorted = sort.sorted(rows, accessors) */
  function sorted<T>(rows: Ref<readonly T[]> | ComputedRef<readonly T[]>, accessors: SortAccessors<T, K>) {
    return computed(() => sortRows(rows.value, state.value, accessors))
  }
  /** DeskList 插槽等非 ref 场景：直接对数组排序。 */
  function sortArray<T>(rows: readonly T[], accessors: SortAccessors<T, K>): T[] {
    return sortRows(rows, state.value, accessors)
  }

  return { state, options, toggle, pick, flip, reset, sorted, sortArray }
}

/**
 * 列表行纯逻辑：客户端排序、追加去重、渐进渲染计数。
 * 无框架/无导入依赖，runtime 测试（tests/sort.test.cjs）可直接加载转译结果。
 *
 * 排序只作用于已加载到前端的行（本页或已加载页），不改变后端请求参数；
 * 调用方应在 UI 上标注范围（「本页排序」/「已加载内排序」），避免误以为全量排序。
 */

export type SortDir = 'asc' | 'desc'

export interface SortState<K extends string = string> {
  /** null 表示默认顺序（服务端返回顺序），不做客户端排序。 */
  key: K | null
  dir: SortDir
}

/** 可排序值：数字按数值、字符串按 zh-CN 自然序、布尔 false < true。 */
export type SortValue = number | string | boolean | null | undefined

export type SortAccessors<T, K extends string> = Record<K, (row: T) => SortValue>

export function emptySort<K extends string = string>(): SortState<K> {
  return { key: null, dir: 'asc' }
}

/**
 * 点击表头：同列切换升/降序；换列回到该列的默认方向
 * （时间/金额类通常默认 desc 先看最新/最大，到期类默认 asc 先看最近到期）。
 */
export function toggleSort<K extends string>(
  state: SortState<K>,
  key: K,
  defaultDir: SortDir = 'asc',
): SortState<K> {
  if (state.key === key) return { key, dir: state.dir === 'asc' ? 'desc' : 'asc' }
  return { key, dir: defaultDir }
}

/** 排序下拉选列：空值回到默认顺序；选新列用该列默认方向。 */
export function pickSort<K extends string>(
  state: SortState<K>,
  key: K | '',
  defaultDir: SortDir = 'asc',
): SortState<K> {
  if (!key) return emptySort()
  if (state.key === key) return state
  return { key, dir: defaultDir }
}

export function flipSort<K extends string>(state: SortState<K>): SortState<K> {
  if (!state.key) return state
  return { key: state.key, dir: state.dir === 'asc' ? 'desc' : 'asc' }
}

/** 表头 aria-sort 取值：未排序列为 'none'。 */
export function ariaSort<K extends string>(
  state: SortState<K>,
  key: K,
): 'ascending' | 'descending' | 'none' {
  if (state.key !== key) return 'none'
  return state.dir === 'asc' ? 'ascending' : 'descending'
}

function isMissing(value: SortValue): boolean {
  return value === null || value === undefined || (typeof value === 'number' && !Number.isFinite(value))
}

/**
 * 单值比较（升序语义）。缺失值（null/undefined/NaN/Infinity）恒排最后，
 * 与升降序无关——调用方在降序时不要对缺失参与的结果取反，见 sortRows。
 */
export function compareSortValues(a: SortValue, b: SortValue): number {
  const aMissing = isMissing(a)
  const bMissing = isMissing(b)
  if (aMissing || bMissing) return aMissing && bMissing ? 0 : aMissing ? 1 : -1
  if (typeof a === 'number' && typeof b === 'number') return a - b
  if (typeof a === 'boolean' && typeof b === 'boolean') return Number(a) - Number(b)
  // 混合类型统一按字符串自然序（numeric 让 "item2" < "item10"）。
  return String(a).localeCompare(String(b), 'zh-CN', { numeric: true, sensitivity: 'base' })
}

/**
 * 稳定排序：相等行保持原相对顺序（不依赖引擎 sort 稳定性，显式带下标）。
 * key 为 null 或访问器缺失时原样返回新数组，不改动入参。
 */
export function sortRows<T, K extends string>(
  rows: readonly T[],
  state: SortState<K>,
  accessors: SortAccessors<T, K>,
): T[] {
  const accessor = state.key ? accessors[state.key] : undefined
  if (!accessor) return [...rows]
  const sign = state.dir === 'desc' ? -1 : 1
  return rows
    .map((row, index) => ({ row, index, value: accessor(row) }))
    .sort((a, b) => {
      const aMissing = isMissing(a.value)
      const bMissing = isMissing(b.value)
      if (aMissing || bMissing) {
        // 缺失恒最后，不随方向翻转；同为缺失保持原序。
        if (aMissing && bMissing) return a.index - b.index
        return aMissing ? 1 : -1
      }
      const compared = compareSortValues(a.value, b.value)
      return compared !== 0 ? compared * sign : a.index - b.index
    })
    .map((entry) => entry.row)
}

/**
 * 「加载更多」追加下一页：按 id 去重（并发插入会让分页窗口重叠），
 * 保留已有行顺序与对象（行内编辑/展开状态不丢），新行接在后面。
 */
export function appendUnique<T>(
  existing: readonly T[],
  incoming: readonly T[],
  keyOf: (row: T) => string | number,
): T[] {
  const seen = new Set(existing.map(keyOf))
  const merged = [...existing]
  for (const row of incoming) {
    const key = keyOf(row)
    if (seen.has(key)) continue
    seen.add(key)
    merged.push(row)
  }
  return merged
}

/** 渐进渲染：每批默认 50 行，避免百行级列表一次性挂载卡顿。 */
export const RENDER_BATCH = 50

export function nextVisibleCount(current: number, total: number, batch = RENDER_BATCH): number {
  return Math.min(Math.max(current, 0) + Math.max(batch, 1), Math.max(total, 0))
}

/** 服务端分页是否还有下一页可加载（以 Paged.total 为准）。 */
export function hasNextPage(loaded: number, total: number): boolean {
  return loaded < total
}

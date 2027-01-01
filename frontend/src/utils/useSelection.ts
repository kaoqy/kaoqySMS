import { reactive } from 'vue'

/**
 * 后台列表批量模式的共享编排（以 Orders.vue 为标准抽出）：
 * checkbox + selected Set + 确认框汇总 + 顺序逐个调用单条接口
 * + 部分失败保留选中 + 汇总 toast + 局部 patch。
 * 无批量后端接口，逐个调用是刻意的：失败可逐条定位、保留选中重试。
 *
 * 纯逻辑（toggleInSet/pruneSelection/nameSummary/runBulk）无框架依赖，
 * tests/selection.test.cjs 直接加载转译结果验证。
 */

export function toggleInSet(selected: Set<number>, id: number, on: boolean): void {
  if (on) selected.add(id)
  else selected.delete(id)
}

/** 只保留 valid 内的选中 id：翻页/筛选/刷新后清掉不在当前页的选择。 */
export function pruneSelection(selected: Set<number>, valid: Iterable<number>): void {
  const keep = new Set(valid)
  for (const id of [...selected]) {
    if (!keep.has(id)) selected.delete(id)
  }
}

/** 确认框汇总名单：前 max 个 +「等 N 个」，避免长名单撑爆弹窗。 */
export function nameSummary(names: readonly string[], max = 5): string {
  if (names.length <= max) return names.join('、')
  return `${names.slice(0, max).join('、')} 等 ${names.length} 个`
}

export interface BulkResult<T> {
  ok: T[]
  failed: T[]
}

/**
 * 顺序逐个执行批量动作（不并发打上游/后端）。
 * action 返回 false 视为该条失败（其内部负责乐观 patch/回滚与静默报错）；
 * 抛错同样计为失败并继续后续条目，不中断整批。
 */
export async function runBulk<T>(
  targets: readonly T[],
  action: (target: T) => Promise<boolean>,
  onProgress?: (done: number, total: number) => void,
): Promise<BulkResult<T>> {
  const ok: T[] = []
  const failed: T[] = []
  for (const [index, target] of targets.entries()) {
    onProgress?.(index + 1, targets.length)
    let done = false
    try {
      done = await action(target)
    } catch {
      done = false
    }
    ;(done ? ok : failed).push(target)
  }
  return { ok, failed }
}

export interface Selection {
  /** reactive Set：模板里 selected.size / selected.has(id) 直接用。 */
  selected: Set<number>
  toggle: (id: number, on: boolean) => void
  clear: () => void
  /** 翻页/刷新后调用：只保留当前页仍存在的选中。 */
  prune: (valid: Iterable<number>) => void
  /** 批量完成后调用：只保留失败项选中，方便重试。 */
  retainFailed: (failed: Iterable<number>) => void
}

export function useSelection(): Selection {
  const selected = reactive(new Set<number>())
  return {
    selected,
    toggle: (id, on) => toggleInSet(selected, id, on),
    clear: () => selected.clear(),
    prune: (valid) => pruneSelection(selected, valid),
    // 精确置为失败集：批量中途被刷新/清选清掉的选择也能恢复失败项。
    retainFailed: (failed) => {
      selected.clear()
      for (const id of failed) selected.add(id)
    },
  }
}

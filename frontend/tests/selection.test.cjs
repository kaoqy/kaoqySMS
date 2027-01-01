const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { resolve } = require('node:path')
const { test } = require('node:test')
const ts = require('typescript')

// Same loader pattern as sort.test.cjs; useSelection imports vue for reactive(),
// so pass the real require through.
function loadModule(name) {
  const source = readFileSync(resolve(__dirname, '../src', `utils/${name}.ts`), 'utf8')
  // target 与 tsconfig 一致（ES2020），否则 Set spread 会被降级成空数组。
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  })
  const exports = {}
  Function('require', 'exports', outputText)(require, exports)
  return exports
}

const { toggleInSet, pruneSelection, nameSummary, runBulk, useSelection } = loadModule('useSelection')

test('toggleInSet adds and removes ids idempotently', () => {
  const selected = new Set()
  toggleInSet(selected, 1, true)
  toggleInSet(selected, 1, true)
  toggleInSet(selected, 2, true)
  assert.deepEqual([...selected], [1, 2])
  toggleInSet(selected, 1, false)
  toggleInSet(selected, 99, false)
  assert.deepEqual([...selected], [2])
})

test('pruneSelection keeps only ids still on the page (retainFailed semantics)', () => {
  const selected = new Set([1, 2, 3, 4])
  pruneSelection(selected, [2, 4, 9])
  assert.deepEqual([...selected], [2, 4])
  pruneSelection(selected, [])
  assert.equal(selected.size, 0)
})

test('nameSummary lists up to max names then folds the rest into a count', () => {
  assert.equal(nameSummary([]), '')
  assert.equal(nameSummary(['甲']), '甲')
  assert.equal(nameSummary(['甲', '乙', '丙', '丁', '戊']), '甲、乙、丙、丁、戊')
  assert.equal(nameSummary(['甲', '乙', '丙', '丁', '戊', '己']), '甲、乙、丙、丁、戊 等 6 个')
  assert.equal(nameSummary(['a', 'b', 'c'], 2), 'a、b 等 3 个')
})

test('runBulk runs sequentially, reports progress and splits ok/failed', async () => {
  const order = []
  const progress = []
  const { ok, failed } = await runBulk([1, 2, 3, 4], async (id) => {
    order.push(`start:${id}`)
    await Promise.resolve()
    order.push(`end:${id}`)
    if (id === 3) throw new Error('boom')
    return id !== 2
  }, (done, total) => progress.push(`${done}/${total}`))
  // 顺序执行：上一条结束才开始下一条，抛错不中断整批。
  assert.deepEqual(order, [
    'start:1', 'end:1', 'start:2', 'end:2',
    'start:3', 'end:3', 'start:4', 'end:4',
  ])
  assert.deepEqual(ok, [1, 4])
  assert.deepEqual(failed, [2, 3])
  assert.deepEqual(progress, ['1/4', '2/4', '3/4', '4/4'])
})

test('runBulk with no targets is a no-op', async () => {
  assert.deepEqual(await runBulk([], async () => true), { ok: [], failed: [] })
})

test('useSelection exposes a reactive set with toggle/clear/prune/retainFailed', () => {
  const { selected, toggle, clear, prune, retainFailed } = useSelection()
  toggle(1, true)
  toggle(2, true)
  toggle(3, true)
  assert.equal(selected.size, 3)
  assert.ok(selected.has(2))
  retainFailed([3])
  assert.deepEqual([...selected], [3])
  toggle(4, true)
  prune([4, 5])
  assert.deepEqual([...selected], [4])
  clear()
  assert.equal(selected.size, 0)
})

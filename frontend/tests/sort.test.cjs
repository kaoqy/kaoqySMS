const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { resolve } = require('node:path')
const { test } = require('node:test')
const ts = require('typescript')

// Same loader pattern as runtime.test.cjs: exercise pure TS modules under Node.
function loadPureModule(name) {
  const source = readFileSync(resolve(__dirname, '../src', `utils/${name}.ts`), 'utf8')
  const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } })
  const exports = {}
  Function('exports', outputText)(exports)
  return exports
}

const {
  RENDER_BATCH, appendUnique, ariaSort, compareSortValues, emptySort, flipSort,
  hasNextPage, nextVisibleCount, pickSort, sortRows, toggleSort,
} = loadPureModule('sortRows')
const { buildCsv, csvFilename } = loadPureModule('csvExport')

test('toggleSort flips same column, new column uses its default direction', () => {
  assert.deepEqual(toggleSort(emptySort(), 'created', 'desc'), { key: 'created', dir: 'desc' })
  assert.deepEqual(toggleSort({ key: 'created', dir: 'desc' }, 'created', 'desc'), { key: 'created', dir: 'asc' })
  assert.deepEqual(toggleSort({ key: 'created', dir: 'asc' }, 'expire', 'asc'), { key: 'expire', dir: 'asc' })
  assert.deepEqual(toggleSort(emptySort(), 'name'), { key: 'name', dir: 'asc' })
})

test('pickSort resets on empty, keeps direction on same column; flipSort ignores empty state', () => {
  assert.deepEqual(pickSort({ key: 'amount', dir: 'asc' }, ''), { key: null, dir: 'asc' })
  assert.deepEqual(pickSort({ key: 'amount', dir: 'asc' }, 'amount', 'desc'), { key: 'amount', dir: 'asc' })
  assert.deepEqual(pickSort(emptySort(), 'amount', 'desc'), { key: 'amount', dir: 'desc' })
  assert.deepEqual(flipSort(emptySort()), { key: null, dir: 'asc' })
  assert.deepEqual(flipSort({ key: 'amount', dir: 'desc' }), { key: 'amount', dir: 'asc' })
})

test('ariaSort reports ascending/descending only for the active column', () => {
  assert.equal(ariaSort({ key: 'amount', dir: 'desc' }, 'amount'), 'descending')
  assert.equal(ariaSort({ key: 'amount', dir: 'asc' }, 'amount'), 'ascending')
  assert.equal(ariaSort({ key: 'amount', dir: 'asc' }, 'created'), 'none')
  assert.equal(ariaSort(emptySort(), 'created'), 'none')
})

test('compareSortValues: numbers numeric, strings natural, booleans, missing last', () => {
  assert.ok(compareSortValues(2, 10) < 0)
  assert.ok(compareSortValues('item2', 'item10') < 0)
  assert.ok(compareSortValues(false, true) < 0)
  assert.ok(compareSortValues(null, 0) > 0)
  assert.ok(compareSortValues(undefined, '') > 0)
  assert.ok(compareSortValues(Number.NaN, 1) > 0)
  assert.equal(compareSortValues(null, undefined), 0)
})

const rows = [
  { id: 1, amount: 30, created: 300, name: '乙' },
  { id: 2, amount: null, created: 100, name: '甲' },
  { id: 3, amount: 10, created: null, name: '丙' },
  { id: 4, amount: 30, created: 200, name: '丁' },
]
const accessors = { amount: r => r.amount, created: r => r.created, name: r => r.name }
const ids = list => list.map(r => r.id)

test('sortRows sorts asc/desc, missing values stay last in both directions, ties keep order', () => {
  assert.deepEqual(ids(sortRows(rows, { key: 'amount', dir: 'asc' }, accessors)), [3, 1, 4, 2])
  assert.deepEqual(ids(sortRows(rows, { key: 'amount', dir: 'desc' }, accessors)), [1, 4, 3, 2])
  assert.deepEqual(ids(sortRows(rows, { key: 'created', dir: 'desc' }, accessors)), [1, 4, 2, 3])
  assert.deepEqual(ids(sortRows(rows, { key: 'created', dir: 'asc' }, accessors)), [2, 4, 1, 3])
})

test('sortRows with no key or unknown accessor returns a copy in original order', () => {
  const copy = sortRows(rows, emptySort(), accessors)
  assert.deepEqual(ids(copy), [1, 2, 3, 4])
  assert.notEqual(copy, rows)
  assert.deepEqual(ids(sortRows(rows, { key: 'nope', dir: 'asc' }, accessors)), [1, 2, 3, 4])
  assert.deepEqual(ids(rows), [1, 2, 3, 4]) // 入参不被改动
})

test('appendUnique dedupes overlapping pages and keeps existing row objects', () => {
  const first = [{ id: 1 }, { id: 2 }]
  const merged = appendUnique(first, [{ id: 2 }, { id: 3 }, { id: 3 }, { id: 4 }], r => r.id)
  assert.deepEqual(ids(merged), [1, 2, 3, 4])
  assert.equal(merged[1], first[1])
  assert.deepEqual(appendUnique([], [], r => r.id), [])
})

test('progressive rendering batch and next-page judgement', () => {
  assert.equal(RENDER_BATCH, 50)
  assert.equal(nextVisibleCount(50, 230), 100)
  assert.equal(nextVisibleCount(200, 230), 230)
  assert.equal(nextVisibleCount(230, 230), 230)
  assert.equal(nextVisibleCount(0, 0), 0)
  assert.equal(hasNextPage(100, 230), true)
  assert.equal(hasNextPage(230, 230), false)
  assert.equal(hasNextPage(0, 0), false)
})

test('buildCsv quotes commas/quotes/newlines, CRLF rows, empty for null', () => {
  assert.equal(
    buildCsv(['名称', '备注'], [['a,b', '说"好"'], ['多\n行', null], [42, true]]),
    '名称,备注\r\n"a,b","说""好"""\r\n"多\n行",\r\n42,true',
  )
  assert.equal(buildCsv(['a'], []), 'a')
})

test('buildCsv guards formula injection in strings but keeps negative numbers', () => {
  assert.equal(
    buildCsv(['x'], [['=SUM(A1:A2)'], ['+cmd'], ['-2+3'], ['@SUM(1)'], [-5], ['普通']]),
    "x\r\n'=SUM(A1:A2)\r\n'+cmd\r\n'-2+3\r\n'@SUM(1)\r\n-5\r\n普通",
  )
})

test('csvFilename carries a local date suffix', () => {
  assert.equal(csvFilename('numbers', new Date(2027, 0, 1)), 'numbers-20270101.csv')
  assert.equal(csvFilename('orders', new Date(2026, 11, 31)), 'orders-20261231.csv')
})

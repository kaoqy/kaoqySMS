const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { resolve } = require('node:path')
const { test } = require('node:test')
const ts = require('typescript')

function loadPureModule(name) {
  const source = readFileSync(resolve(__dirname, '../src', `utils/${name}.ts`), 'utf8')
  const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } })
  const exports = {}
  Function('exports', outputText)(exports)
  return exports
}

const { normalizeTrend, trendTotals, niceCeil, chartGeometry, shortDay } = loadPureModule('trendChart')

test('normalizeTrend pads missing series and drops junk values', () => {
  const points = normalizeTrend({ days: ['2027-01-01', '2027-01-02'], sms: [3, -1], orders_paid: [1.9] })
  assert.deepEqual(points, [
    { day: '2027-01-01', sms: 3, ordersPaid: 1, siteUsers: 0, redemptions: 0 },
    { day: '2027-01-02', sms: 0, ordersPaid: 0, siteUsers: 0, redemptions: 0 },
  ])
  assert.deepEqual(normalizeTrend(null), [])
  assert.deepEqual(normalizeTrend({}), [])
})

test('trendTotals and niceCeil', () => {
  const points = normalizeTrend({ days: ['a', 'b'], sms: [5, 9], orders_paid: [2, 1], site_users: [1, 0], redemptions: [0, 3] })
  assert.deepEqual(trendTotals(points), { sms: 14, ordersPaid: 3, siteUsers: 1, redemptions: 3, peakSms: 9 })
  assert.equal(niceCeil(0), 4)
  assert.equal(niceCeil(9), 10)
  assert.equal(niceCeil(23), 25)
  assert.equal(niceCeil(41), 50)
  assert.equal(niceCeil(100), 100)
})

test('chartGeometry keeps bars/dots inside the plot area', () => {
  const points = normalizeTrend({
    days: Array.from({ length: 14 }, (_, i) => `2027-01-${String(i + 1).padStart(2, '0')}`),
    sms: [0, 4, 9, 2, 12, 7, 3, 5, 8, 1, 6, 10, 4, 11],
    orders_paid: [0, 1, 0, 2, 1, 0, 1, 3, 0, 1, 2, 0, 1, 2],
  })
  const geo = chartGeometry(points, 720, 220)
  assert.equal(geo.bars.length, 14)
  assert.equal(geo.dots.length, 14)
  for (const bar of geo.bars) {
    assert.ok(bar.x >= geo.padLeft - 1 && bar.x + bar.w <= geo.width - geo.padRight + 1)
    assert.ok(bar.y >= geo.padTop - 1 && bar.y + bar.h <= geo.height - geo.padBottom + 1)
  }
  assert.deepEqual(geo.labelIndexes, [0, 4, 8, 13])
  assert.equal(shortDay('2027-01-05'), '1/5')
  assert.equal(shortDay('bad'), 'bad')
})

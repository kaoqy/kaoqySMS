const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { resolve } = require('node:path')
const { test } = require('node:test')
const ts = require('typescript')

function loadPureModule(relativePath) {
  const source = readFileSync(resolve(__dirname, '../src', relativePath), 'utf8')
  const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } })
  const exports = {}
  Function('exports', outputText)(exports)
  return exports
}

const { ratio, clampRate, percentText, healthAlerts, ratioBars, healthScore, healthGrade } =
  loadPureModule('utils/dashboardHealth.ts')

test('ratio: 0 分母 / 缺字段 / 非数返回 null，不画假 0%', () => {
  assert.equal(ratio(0, 0), null)
  assert.equal(ratio(5, 0), null)
  assert.equal(ratio(undefined, 10), null)
  assert.equal(ratio(5, undefined), null)
  assert.equal(ratio(null, null), null)
  assert.equal(ratio(NaN, 10), null)
  assert.equal(ratio(5, -1), null)
})

test('ratio: 正常占比并钳制到 [0,1]', () => {
  assert.equal(ratio(1, 4), 0.25)
  assert.equal(ratio(0, 4), 0)
  assert.equal(ratio(12, 10), 1)
  assert.equal(ratio(-2, 10), 0)
})

test('clampRate / percentText', () => {
  assert.equal(clampRate(0.83), 0.83)
  assert.equal(clampRate(1.4), 1)
  assert.equal(clampRate(-0.2), 0)
  assert.equal(clampRate(undefined), null)
  assert.equal(percentText(null), '—')
  assert.equal(percentText(0), '0%')
  assert.equal(percentText(0.834), '83%')
  assert.equal(percentText(1), '100%')
})

test('healthAlerts: 全正常/缺字段无告警，>0 才报且带跳转', () => {
  assert.deepEqual(healthAlerts(null), [])
  assert.deepEqual(healthAlerts({}), [])
  assert.deepEqual(healthAlerts({ accounts_need_relogin: 0, accounts_banned: 0, numbers_expiring_7d: 0, renewals_needed: 0 }), [])
  const alerts = healthAlerts({ accounts_need_relogin: 2, accounts_banned: 1, numbers_expiring_7d: 3, renewals_needed: 4 })
  assert.deepEqual(alerts.map((a) => [a.key, a.count, a.to, a.level]), [
    ['need_relogin', 2, '/admin/accounts?status=need_relogin', 'warn'],
    ['banned', 1, '/admin/accounts?status=banned', 'bad'],
    ['expiring', 3, '/admin/numbers?status=active', 'warn'],
    ['renewals', 4, '/admin/numbers?renewal=1', 'warn'],
  ])
})

test('ratioBars: 四条占比、0 分母为 null、无订单支付率为 null', () => {
  const bars = ratioBars({
    accounts: 10, accounts_active: 8, numbers: 20, numbers_active: 15, numbers_public: 6,
    orders: 4, orders_paid: 3, pay_success_rate: 0.75,
  })
  assert.deepEqual(bars.map((b) => [b.key, b.value]), [
    ['accounts', 0.8], ['numbers_active', 0.75], ['numbers_public', 0.4], ['pay', 0.75],
  ])
  const empty = ratioBars({ accounts: 0, accounts_active: 0, numbers: 0, numbers_active: 0, numbers_public: 0, orders: 0, orders_paid: 0, pay_success_rate: 0 })
  assert.ok(empty.every((b) => b.value === null))
  assert.equal(ratioBars(null).length, 4)
  // pay_success_rate 缺失时回退 orders_paid/orders
  assert.equal(ratioBars({ orders: 4, orders_paid: 1 }).find((b) => b.key === 'pay').value, 0.25)
})

test('healthScore: 加权、缺分量归一、全缺失为 null', () => {
  assert.equal(healthScore(null), null)
  assert.equal(healthScore({}), null)
  assert.equal(healthScore({ accounts: 0, numbers: 0, orders: 0 }), null)
  assert.equal(healthScore({
    accounts: 10, accounts_active: 10, numbers: 10, numbers_active: 10,
    orders: 10, orders_paid: 10, pay_success_rate: 1,
  }), 100)
  // 仅账号分量：8/10 → 80（按剩余权重归一，不被缺失分量拉低）
  assert.equal(healthScore({ accounts: 10, accounts_active: 8 }), 80)
  // 账号 50%*40 + 号码 100%*30，无订单 → (20+30)/70 ≈ 71
  assert.equal(healthScore({ accounts: 10, accounts_active: 5, numbers: 10, numbers_active: 10, orders: 0 }), 71)
})

test('healthGrade 阈值', () => {
  assert.equal(healthGrade(null), null)
  assert.equal(healthGrade(90), '优良')
  assert.equal(healthGrade(89), '注意')
  assert.equal(healthGrade(70), '注意')
  assert.equal(healthGrade(69), '需处理')
})

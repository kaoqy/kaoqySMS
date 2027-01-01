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

const { summarizePayload, auditCategory } = loadPureModule('auditSummary')
const { isAdminSessionExpired } = (() => {
  const source = readFileSync(resolve(__dirname, '../src/api/httpCore.ts'), 'utf8')
  const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } })
  const exports = {}
  Function('exports', outputText)(exports)
  return exports
})()
const { searchSettings, SETTINGS_SECTIONS } = loadPureModule('settingsSearch')

test('summarizePayload labels, formats and redacts secrets', () => {
  const chips = summarizePayload({
    amount: 18, currency: 'HKD', is_public: true,
    tg_bot_token: '123:secret', keys: ['tg_enabled', 'public_rate_limit'],
    nested: { a: 1, b: 2 },
  })
  assert.deepEqual(chips[0], { key: 'amount', label: '金额', value: '18' })
  assert.equal(chips.find((c) => c.key === 'is_public').value, '是')
  assert.equal(chips.find((c) => c.key === 'tg_bot_token').value, '••••••')
  assert.equal(chips.find((c) => c.key === 'keys').value, 'tg_enabled、public_rate_limit')
  assert.deepEqual(summarizePayload(null), [])
  assert.deepEqual(summarizePayload('text'), [])
  assert.ok(summarizePayload(Object.fromEntries(Array.from({ length: 20 }, (_, i) => [`k${i}`, i]))).length <= 6)
})

test('auditCategory buckets actions', () => {
  assert.equal(auditCategory('admin_login_failed'), 'auth')
  assert.equal(auditCategory('account_relogin'), 'account')
  assert.equal(auditCategory('proxy_delete'), 'account')
  assert.equal(auditCategory('number_patch'), 'number')
  assert.equal(auditCategory('order_paid'), 'order')
  assert.equal(auditCategory('redeem'), 'order')
  assert.equal(auditCategory('api_key_revoke'), 'site')
  assert.equal(auditCategory('settings_update'), 'system')
  assert.equal(auditCategory('job_run'), 'system')
})

test('isAdminSessionExpired only matches admin auth failures', () => {
  assert.equal(isAdminSessionExpired('/admin/stats', 401, 'AUTH_REQUIRED'), true)
  assert.equal(isAdminSessionExpired('/admin/orders?page=1', 401, 'AUTH_FAILED'), true)
  assert.equal(isAdminSessionExpired('/admin/login', 401, 'AUTH_FAILED'), false)
  assert.equal(isAdminSessionExpired('/site/me', 401, 'AUTH_REQUIRED'), false)
  assert.equal(isAdminSessionExpired('/admin/stats', 403, 'AUTH_REQUIRED'), false)
  assert.equal(isAdminSessionExpired('/admin/stats', 401, 'RATE_LIMITED'), false)
})

test('searchSettings finds sections by label and synonyms', () => {
  assert.equal(searchSettings('推送')[0].id, 'settings-telegram')
  assert.equal(searchSettings('密码')[0].id, 'settings-password')
  assert.equal(searchSettings('mcp')[0].id, 'settings-mcp')
  assert.equal(searchSettings('turnstile')[0].id, 'settings-turnstile')
  assert.deepEqual(searchSettings('不存在的东西xyz'), [])
  assert.deepEqual(searchSettings('  '), [])
  assert.equal(searchSettings('插件')[0].id, 'settings-providers')
  assert.equal(searchSettings('备份')[0].id, 'settings-ops')
  assert.equal(searchSettings('自检')[0].id, 'settings-ops')
  assert.equal(SETTINGS_SECTIONS.length, 11)
})

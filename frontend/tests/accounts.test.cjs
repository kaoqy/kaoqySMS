const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { resolve } = require('node:path')
const { test } = require('node:test')
const ts = require('typescript')

// Exercise the account page's pure logic under Node without a Vite/runtime dependency.
function loadPureModule(relativePath) {
  const source = readFileSync(resolve(__dirname, '../src', relativePath), 'utf8')
  const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } })
  const exports = {}
  Function('exports', outputText)(exports)
  return exports
}

const {
  accountListParams, formProxyChoices,
  formProxyHintText, isProxyChanged, manualResultNotice,
  mergeEditAfterRefresh, mergeProxyOptions, proxySaveFeedbackText,
  removeErrorText, syncResultText, unavailableProxyOption,
  verifyResult,
} = loadPureModule('composables/accounts/accountLogic.ts')

const proxy = (id, name, status = 'active') => ({ id, name, status })

test('account list params omit empty filters', () => {
  assert.deepEqual(accountListParams('', ''),
    { page: 1, size: 100, status: undefined, q: undefined, provider: undefined })
  assert.deepEqual(accountListParams('active', 'a@b.c', 'kitesim'),
    { page: 1, size: 100, status: 'active', q: 'a@b.c', provider: 'kitesim' })
})

test('form proxy choices keep only active proxies plus the current selection', () => {
  const proxies = [proxy(1, 'a'), proxy(2, 'b', 'disabled'), proxy(3, 'c')]
  assert.deepEqual(formProxyChoices(proxies, '').map((p) => p.id), [1, 3])
  assert.deepEqual(formProxyChoices(proxies, '2').map((p) => p.id), [1, 2, 3])
})

test('form proxy hint prefers the error, then loading, then the default text', () => {
  assert.equal(formProxyHintText('读取失败', true), '读取失败')
  assert.equal(formProxyHintText('', true), '正在读取代理清单…')
  assert.match(formProxyHintText('', false), /都会走此代理/)
})

test('proxy changed compares the selection against the current binding', () => {
  assert.equal(isProxyChanged(null, ''), false)
  assert.equal(isProxyChanged({ proxy_id: null, proxy: null }, ''), false)
  assert.equal(isProxyChanged({ proxy_id: null, proxy: null }, '5'), true)
  assert.equal(isProxyChanged({ proxy_id: 5, proxy: proxy(5, 'a') }, '5'), false)
  assert.equal(isProxyChanged({ proxy_id: 5, proxy: proxy(5, 'a') }, ''), true)
})

test('unavailable proxy option labels disabled and missing bindings', () => {
  const options = [proxy(1, 'a')]
  assert.equal(unavailableProxyOption(null, options), null)
  assert.equal(unavailableProxyOption({ proxy_id: null, proxy: null }, options), null)
  assert.equal(unavailableProxyOption({ proxy_id: 1, proxy: proxy(1, 'a') }, options), null)
  assert.deepEqual(unavailableProxyOption({ proxy_id: 9, proxy: proxy(9, '旧代理', 'disabled') }, options),
    { id: 9, label: '旧代理（已停用） · #9' })
  assert.deepEqual(unavailableProxyOption({ proxy_id: 9, proxy: null }, options),
    { id: 9, label: '代理不存在 · #9' })
})

test('merge proxy options dedupes pages, includes the active bound proxy and sorts', () => {
  const pages = [[proxy(2, 'b'), proxy(1, 'a')], [proxy(2, 'b2'), proxy(3, 'a')]]
  assert.deepEqual(mergeProxyOptions(pages, proxy(4, 'd')).map((p) => [p.id, p.name]),
    [[1, 'a'], [3, 'a'], [2, 'b2'], [4, 'd']])
  // A disabled bound proxy is not merged into the selectable options.
  assert.deepEqual(mergeProxyOptions(pages, proxy(4, 'd', 'disabled')).map((p) => p.id), [1, 3, 2])
  assert.deepEqual(mergeProxyOptions([], null), [])
})

test('account action result texts match the original wording', () => {
  assert.equal(proxySaveFeedbackText(null), '已解除代理绑定，账号将直接连接。')
  assert.equal(proxySaveFeedbackText(3), '已保存代理绑定。')
  assert.equal(syncResultText({ imported: 1, updated: 2, total: 5 }), '同步完成：新增 1 / 更新 2 / 共 5')
  assert.deepEqual(verifyResult({ valid: true }), { text: 'Token 有效' })
  assert.deepEqual(verifyResult({ valid: false, message: '过期了' }), { text: '过期了', tone: 'warn' })
  assert.deepEqual(verifyResult({ valid: false }), { text: 'Token 已失效', tone: 'warn' })
})

test('manual result notice follows login outcome and try-login choice', () => {
  assert.deepEqual(manualResultNotice({ login: { ok: true, message: '欢迎' } }, true),
    { tone: 'success', text: '欢迎' })
  assert.deepEqual(manualResultNotice({ login: { ok: true, message: '' } }, true),
    { tone: 'success', text: '已添加并登录' })
  assert.deepEqual(manualResultNotice({ login: { ok: false, message: '密码错' } }, true),
    { tone: 'warning', text: '密码错' })
  assert.deepEqual(manualResultNotice({}, true), { tone: 'warning', text: '已添加，但登录失败' })
  assert.deepEqual(manualResultNotice({ login: { ok: false, message: 'x' } }, false),
    { tone: 'success', text: '已添加账号，未尝试登录' })
})

test('remove error text special-cases the 409 conflict', () => {
  assert.equal(removeErrorText(true, 409, 'conflict'), '该账号仍有生效号码，无法删除。')
  assert.equal(removeErrorText(true, 500, '后端错误'), '后端错误')
  assert.equal(removeErrorText(false, undefined, undefined), '删除账号失败')
})

test('edit merge after refresh only follows fields the user has not touched', () => {
  const previous = { status: 'active', note: '旧备注' }
  const result = { status: 'disabled', note: '新备注' }
  assert.deepEqual(mergeEditAfterRefresh({ status: 'active', note: '旧备注' }, previous, result),
    { status: 'disabled', note: '新备注' })
  assert.deepEqual(mergeEditAfterRefresh({ status: 'active', note: '正在编辑' }, previous, result),
    { status: 'disabled', note: '正在编辑' })
  assert.deepEqual(mergeEditAfterRefresh({ status: 'pending', note: '' },
    { status: 'active', note: null }, { status: 'disabled', note: null }),
    { status: 'pending', note: '' })
})

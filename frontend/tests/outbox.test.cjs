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

const { outboxStatusLabel, outboxStatusTone, canShowSendEntry } =
  loadPureModule('utils/outbox.ts')

test('发信箱状态文案与色调', () => {
  assert.equal(outboxStatusLabel('sent'), '已发送')
  assert.equal(outboxStatusLabel('failed'), '发送失败')
  assert.equal(outboxStatusLabel('queued'), '排队中')
  assert.equal(outboxStatusLabel(null), '已发送')
  assert.equal(outboxStatusTone('failed'), 'bad')
  assert.equal(outboxStatusTone('sending'), 'warn')
  assert.equal(outboxStatusTone('delivered'), 'ok')
})

test('发信入口仅支持发信的 provider 显示', () => {
  assert.equal(canShowSendEntry({ can_send: true, provider: 'dial' }), true)
  assert.equal(canShowSendEntry({ can_send: false, provider: 'kitesim' }), false)
  assert.equal(canShowSendEntry({ provider: 'kitesim' }), false)
  assert.equal(canShowSendEntry({ provider: 'dial' }), true)
  assert.equal(canShowSendEntry(null), false)
  assert.equal(canShowSendEntry(undefined), false)
})

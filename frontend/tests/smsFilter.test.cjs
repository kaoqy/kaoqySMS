const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { resolve } = require('node:path')
const { test } = require('node:test')
const ts = require('typescript')
const source = readFileSync(resolve(__dirname, '../src/utils/smsFilter.ts'), 'utf8')
const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } })
const mod = {}
Function("exports", outputText)(mod)
const { filterSms, smsMatches, normalizeSmsQuery } = mod
const items = [
  { sender: 'Signal Desk', content: '验证码 483921', code: '483921' },
  { sender: 'Workspace', content: '周报已生成', code: null },
  { sender: null, content: 'HELLO world', code: null },
]
test('sms filter matches sender, content and code case-insensitively', () => {
  assert.equal(filterSms(items, 'signal').length, 1)
  assert.equal(filterSms(items, '周报').length, 1)
  assert.equal(filterSms(items, '4839').length, 1)
  assert.equal(filterSms(items, 'hello').length, 1)
  assert.equal(filterSms(items, '不存在').length, 0)
})
test('sms filter blank query returns all and trims', () => {
  assert.equal(filterSms(items, '  ').length, 3)
  assert.equal(normalizeSmsQuery('  AbC '), 'abc')
  assert.equal(smsMatches(items[1], ''), true)
})

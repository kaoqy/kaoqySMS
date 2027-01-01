const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { resolve } = require('node:path')
const { test } = require('node:test')
const ts = require('typescript')

function loadPureModule(name) {
  const source = readFileSync(resolve(__dirname, '../src/utils', `${name}.ts`), 'utf8')
  const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } })
  const exports = {}
  Function('exports', outputText)(exports)
  return exports
}

const { required, email, minLength, maxLength, passwordStrength, sameAs, firstError, allValid } =
  loadPureModule('validation')

test('required trims whitespace', () => {
  assert.equal(required('', '邮箱'), '请填写邮箱')
  assert.equal(required('   ', '邮箱'), '请填写邮箱')
  assert.equal(required(' a ', '邮箱'), '')
})

test('email format', () => {
  assert.equal(email(''), '请填写邮箱')
  assert.equal(email('a@b'), '邮箱格式不正确')
  assert.equal(email('a b@c.com'), '邮箱格式不正确')
  assert.equal(email('a@c.co'), '')
  assert.equal(email(' user+tag@sub.example.com '), '')
})

test('length checks', () => {
  assert.equal(minLength('abc', 6, '密码'), '密码至少 6 位')
  assert.equal(minLength('abcdef', 6, '密码'), '')
  assert.equal(maxLength('abcdef', 5, '备注'), '备注最多 5 位')
  assert.equal(maxLength('abc', 5, '备注'), '')
})

test('password strength tiers', () => {
  assert.equal(passwordStrength(''), 0)
  assert.equal(passwordStrength('abc'), 1)
  assert.equal(passwordStrength('abcdefgh'), 1)
  assert.equal(passwordStrength('abcd1234'), 2)
  assert.equal(passwordStrength('Abcd1234!xyz'), 3)
})

test('sameAs / firstError / allValid', () => {
  assert.equal(sameAs('a', 'b', '密码'), '两次输入的密码不一致')
  assert.equal(sameAs('a', 'a', '密码'), '')
  assert.equal(firstError('', '', 'x', 'y'), 'x')
  assert.equal(firstError('', ''), '')
  assert.equal(allValid({ a: '', b: '' }), true)
  assert.equal(allValid({ a: '', b: 'err' }), false)
})

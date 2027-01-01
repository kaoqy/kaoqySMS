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

const { GOTO_KEYS, isTypingTarget, nextGoto } = loadPureModule('shortcuts')

test('g then letter navigates', () => {
  assert.deepEqual(nextGoto(false, 'g'), { pending: true, to: null })
  assert.deepEqual(nextGoto(true, 'n'), { pending: false, to: '/admin/numbers' })
  assert.deepEqual(nextGoto(true, 'O'), { pending: false, to: '/admin/orders/new' })
})

test('unknown second key cancels, non-g does nothing', () => {
  assert.deepEqual(nextGoto(true, 'x'), { pending: false, to: null })
  assert.deepEqual(nextGoto(false, 'n'), { pending: false, to: null })
  assert.deepEqual(nextGoto(true, 'g'), { pending: false, to: null })
})

test('goto map covers admin sections', () => {
  for (const path of Object.values(GOTO_KEYS)) assert.ok(path.startsWith('/admin'))
  assert.equal(isTypingTarget(null), false)
})

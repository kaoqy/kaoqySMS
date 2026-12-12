const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { resolve } = require('node:path')
const { test } = require('node:test')
const ts = require('typescript')

// Exercise the same small TS modules under Node without a Vite/runtime dependency.
function loadPureModule(name) {
  const source = readFileSync(resolve(__dirname, '../src/utils', `${name}.ts`), 'utf8')
  const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } })
  const exports = {}
  Function('exports', outputText)(exports)
  return exports
}

const { expiryTimestamp, secondsBeforeExpiry, numberValidity } = loadPureModule('expiry')
const { readRetryAfter, refreshDeadline, cooldownSeconds } = loadPureModule('refresh')

const instant = Date.UTC(2026, 11, 12, 4, 0, 0)

test('service and payment deadlines accept offsets and interpret legacy values as Shanghai', () => {
  assert.equal(expiryTimestamp('2026-12-12 12:00:00'), instant)
  assert.equal(expiryTimestamp('2026-12-12T12:00:00+08:00'), instant)
  assert.equal(expiryTimestamp('2026-12-12T04:00:00Z'), instant)
  assert.equal(expiryTimestamp('2026-12-11T20:00:00-08:00'), instant)
  assert.equal(expiryTimestamp('2026-12-12'), null)
  assert.equal(expiryTimestamp('bad'), null)
  assert.equal(expiryTimestamp('2026-02-30T12:00:00+08:00'), null)
})

test('validity distinguishes unknown, sub-day, imminent and expired records', () => {
  assert.deepEqual(numberValidity(null, null), { tone: 'mute', text: '到期时间未知' })
  assert.deepEqual(numberValidity(null, 0), { tone: 'warn', text: '剩余不足 1 天' })
  assert.deepEqual(numberValidity(8 * 3600_000 + 14 * 60_000), { tone: 'warn', text: '剩余 8 小时 14 分' })
  assert.equal(numberValidity(57_000).text, '剩余不足 1 分钟')
  assert.equal(numberValidity(7 * 86_400_000 + 1).tone, 'ok')
  assert.equal(numberValidity(7 * 86_400_000).tone, 'warn')
  assert.equal(numberValidity(0).text, '已过期')
  assert.equal(numberValidity(null, -1).tone, 'bad')
  assert.equal(numberValidity(60_000, 9, true).tone, 'bad')
})

test('payment countdown does not expire before the final fractional second', () => {
  const deadline = '2026-12-12T12:00:00+08:00'
  assert.equal(secondsBeforeExpiry(null, instant), null)
  assert.equal(secondsBeforeExpiry(deadline, instant - 5_001), 6)
  assert.equal(secondsBeforeExpiry(deadline, instant - 1), 1)
  assert.equal(secondsBeforeExpiry(deadline, instant), 0)
})

test('reads Retry-After delays and dates, rejects invalid inputs', () => {
  assert.equal(readRetryAfter('17', instant), 17)
  assert.equal(readRetryAfter(new Date(instant + 11_000).toUTCString(), instant), 11)
  assert.equal(readRetryAfter('0', instant), 1)
  assert.equal(readRetryAfter('-1', instant), null)
  assert.equal(readRetryAfter('broken', instant), null)
  assert.equal(readRetryAfter(undefined, instant), null)
})

test('refresh cooldown uses a deadline and cannot be shortened by later responses', () => {
  const first = refreshDeadline(0, 10, instant)
  const second = refreshDeadline(first, 16, instant + 4_000)
  assert.equal(cooldownSeconds(first, instant + 2_501), 8)
  assert.equal(cooldownSeconds(second, instant + 19_999), 1)
  assert.equal(cooldownSeconds(second, instant + 20_000), 0)
  assert.equal(refreshDeadline(second, 8, instant + 5_000), second)
  assert.equal(refreshDeadline(second, Number.NaN, instant), second)
})

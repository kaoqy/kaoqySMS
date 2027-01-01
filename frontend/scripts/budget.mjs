#!/usr/bin/env node
/**
 * 前端体积预算：防止依赖/大组件悄悄把首屏撑回去。
 * 用法：npm run build && npm run budget
 * 超预算退出码 1，CI 可直接挂。
 */
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { gzipSync } from 'node:zlib'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const dist = join(dirname(fileURLToPath(import.meta.url)), '..', 'dist', 'assets')
const BUDGETS = [
  { label: 'vendor (vue/router/pinia)', pattern: /^vendor-.*\.js$/, maxGzip: 55_000 },
  { label: 'index (应用入口)', pattern: /^index-.*\.js$/, maxGzip: 16_000 },
  { label: '单页 chunk 上限', pattern: /^(?!vendor-|index-).*\.js$/, maxGzip: 16_000 },
  { label: 'index CSS', pattern: /^index-.*\.css$/, maxGzip: 8_000 },
]

let files
try {
  files = readdirSync(dist)
} catch {
  console.error('dist/assets 不存在，先 npm run build')
  process.exit(2)
}

let failed = false
for (const budget of BUDGETS) {
  for (const file of files.filter((f) => budget.pattern.test(f))) {
    const raw = readFileSync(join(dist, file))
    const gz = gzipSync(raw).length
    const ok = gz <= budget.maxGzip
    if (!ok) failed = true
    console.log(
      `${ok ? '✓' : '✗'} ${budget.label}: ${file} raw=${statSync(join(dist, file)).size} gzip=${gz} budget=${budget.maxGzip}`,
    )
  }
}
const totalJs = files.filter((f) => f.endsWith('.js'))
  .reduce((sum, f) => sum + gzipSync(readFileSync(join(dist, f))).length, 0)
console.log(`JS gzip 合计 ${totalJs} bytes（${files.filter((f) => f.endsWith('.js')).length} 个 chunk）`)
if (failed) {
  console.error('体积预算超限：检查新依赖或未懒加载的大组件。')
  process.exit(1)
}

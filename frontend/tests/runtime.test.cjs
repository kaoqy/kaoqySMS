const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { dirname, resolve } = require('node:path')
const { test } = require('node:test')
const ts = require('typescript')
const { compileScript, parse } = require('vue/compiler-sfc')
const { createRouter, createMemoryHistory } = require('vue-router')

// Exercise the same small TS modules under Node without a Vite/runtime dependency.
function loadPureModule(name) {
  const source = readFileSync(resolve(__dirname, '../src', name.includes('/') ? `${name}.ts` : `utils/${name}.ts`), 'utf8')
  const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } })
  const exports = {}
  Function('exports', outputText)(exports)
  return exports
}

const { expiryTimestamp, secondsBeforeExpiry, numberValidity } = loadPureModule('expiry')
const { readRetryAfter, refreshDeadline, cooldownSeconds } = loadPureModule('refresh')
const { formatPhone } = loadPureModule('format')
const { createVisibilityPoller } = loadPureModule('polling')
const {
  COUNTRIES, COUNTRY_OPTIONS, DEFAULT_SELECTED_COUNTRIES, PACKAGE_UNKNOWN_LABEL,
  PRICE_UNKNOWN_LABEL, RANDOM_CARD_TITLE, RANDOM_SUMMARY,
  assignmentForCountry, canOrderCandidate, candidateAssignment, candidateKey,
  candidateMatches, countriesParam, countryLabel, groupCandidates,
  hasBuyablePackage, isKnownPrice, isOrderableCandidate,
  isRandomAssignmentNotice, isRandomCandidate, isRandomCountry,
  normalizeCountries, orderPackageId, orderPhoneNumber, packageSummaryLabel,
  pickDefaultCandidate, priceLabel, randomFallbackCountries, toggleCountry,
} = loadPureModule('candidates')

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

test('visibility poller stops hidden ticks, resumes immediately, and avoids overlapping promises', async () => {
  let hidden = false
  const listeners = new Set()
  const timers = new Map()
  let nextTimer = 1
  const visibility = {
    hidden: () => hidden,
    subscribe(listener) { listeners.add(listener); return () => listeners.delete(listener) },
  }
  const fakeTimers = {
    setInterval(handler) { const id = nextTimer++; timers.set(id, handler); return id },
    clearInterval(id) { timers.delete(id) },
  }
  const pending = []
  let ticks = 0
  const poller = createVisibilityPoller({ intervalMs: 1000, visibility, timers: fakeTimers,
    onResume: () => { ticks++; return new Promise(resolve => pending.push(resolve)) },
    tick: () => { ticks++ },
  })
  poller.start()
  assert.equal(timers.size, 1)
  const first = [...timers.values()][0]
  first(); assert.equal(ticks, 1)
  hidden = true; listeners.forEach(fn => fn()); assert.equal(timers.size, 0)
  hidden = false; listeners.forEach(fn => fn()); assert.equal(ticks, 2); assert.equal(timers.size, 1)
  const resumed = [...timers.values()][0]; resumed(); assert.equal(ticks, 2)
  pending.shift()?.(); await Promise.resolve(); resumed(); assert.equal(ticks, 3)
  poller.stop(); assert.equal(timers.size, 0)
})
test('NANP phone presentation keeps the country code and accepts legacy formatting', () => {
  assert.equal(formatPhone('16134907519', '+1 6134907519'), '+1 (613) 490-7519')
  assert.equal(formatPhone('', '+1 6134907519'), '+1 (613) 490-7519')
  assert.deepEqual(['16135550142', '14165550117', '12125550184'].map(n => formatPhone(n)),
    ['+1 (613) 555-0142', '+1 (416) 555-0117', '+1 (212) 555-0184'])
  assert.equal(formatPhone('+1 613490****'), '+1 (613) 490-****')
  assert.equal(formatPhone('+1 （613）490-7519'), '+1 (613) 490-7519')
  assert.equal(formatPhone('442079460958', '+44 20 7946 0958'), '+44 20 7946 0958')
  assert.equal(formatPhone('+1 (613) 490-****'), '+1 (613) 490-****')
})

test('AU +61 presentation does not use NANP grouping', () => {
  assert.equal(formatPhone('61412345678'), '+61 412 345 678')
  assert.equal(formatPhone('', '+61 412345678'), '+61 412 345 678')
  assert.equal(formatPhone('+61 412 345 678'), '+61 412 345 678')
  assert.equal(formatPhone('61212345678'), '+61 2 1234 5678')
  assert.equal(formatPhone('61398765432'), '+61 3 9876 5432')
  assert.equal(formatPhone('+61 412 345 ****'), '+61 412 345 ****')
  // 随机分配占位不被当成号码改写
  assert.equal(formatPhone('', '随机分配'), '随机分配')
})

// Use the real route records and guard with in-memory history and SFC loader fixtures.
// A browser/build still exercises the emitted chunks and actual component rendering.
test('new route components compile and resolve with the expected role guards', async () => {
  const site = { active: false, needsPassword: false, async me() { return this.active } }
  const fakeModules = {
    'vue-router': { createRouter, createWebHistory: createMemoryHistory },
    '@/api/client': { apiGet: async () => ({ needs_setup: false }), setAdminUnauthorizedHandler: () => {} },
    '@/feedback': { useMessage: () => ({ warning: () => {} }) },
    '@/stores/siteAuth': { useSiteAuthStore: () => site },
  }
  const root = resolve(__dirname, '../src')
  const compiled = new Map()
  function component(name) {
    const filename = resolve(root, name.slice(2))
    if (compiled.has(filename)) return compiled.get(filename)
    const { errors, descriptor } = parse(readFileSync(filename, 'utf8'), { filename })
    assert.deepEqual(errors, [])
    const script = compileScript(descriptor, {
      id: filename, inlineTemplate: true,
      fs: { fileExists(path) { try { readFileSync(path); return true } catch { return false } },
        readFile: (path) => readFileSync(path, 'utf8') },
      // No runtime evaluation of components in this unit test.
    })
    const entry = { default: { name: filename.slice(dirname(filename).length + 1), __file: filename } }
    assert.ok(script.content.includes('export default'))
    compiled.set(filename, entry)
    return entry
  }
  const text = readFileSync(resolve(root, 'router/index.ts'), 'utf8')
  const { outputText } = ts.transpileModule(text, { compilerOptions: {
    module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020,
  } })
  const storage = new Map()
  const doc = { title: '' }
  const exports = {}
  Function('require', 'exports', 'document', 'localStorage', outputText)(
    (name) => name.endsWith('.vue') ? component(name) : fakeModules[name], exports, doc,
    { getItem: key => storage.get(key), setItem: (key, value) => storage.set(key, value), removeItem: key => storage.delete(key) },
  )
  const router = exports.default
  const go = async (path, name, title) => {
    await router.push(path)
    assert.equal(router.currentRoute.value.name, name)
    assert.equal(doc.title, `${title} · kaoqySMS`)
  }
  // 兑换目录公开可浏览；兑换动作在页面内再要求登录。
  await go('/shop', 'siteShop', '号码兑换')
  await go('/me', 'siteLogin', '站点登录')
  assert.equal(router.currentRoute.value.query.next, '/me')
  await go('/register', 'siteRegister', '注册站点账号')
  site.active = true
  await go('/login', 'siteMe', '我的工作台')
  await go('/shop', 'siteShop', '号码兑换')
  site.needsPassword = true
  await go('/me', 'siteSetPassword', '设置站点密码')
  assert.equal(router.currentRoute.value.query.next, '/me')
  await go('/login', 'siteSetPassword', '设置站点密码')
  await go('/set-password', 'siteSetPassword', '设置站点密码')
  site.needsPassword = false
  await go('/', 'home', '公开号码目录')
  await go('/set-password', 'siteMe', '我的工作台')
  await go('/shop', 'siteShop', '号码兑换')
  await go('/admin/redeem-codes', 'login', '管理员登录')
  storage.set('kaoqysms_authed', '1')
  await go('/admin/redeem-codes', 'redeemCodes', '兑换码')
  await go('/admin/site-orders', 'siteOrders', '用户兑换订单')
  await go('/admin/site-users', 'siteUsers', '站点用户')
  await go('/admin/proxies', 'proxies', 'SOCKS 代理')
  await go('/unmatched/test', 'notFound', '页面未找到')
})

test('CA/US/AU selection defaults to all three, keeps at least one, and stays in CA,US,AU order', () => {
  assert.deepEqual(DEFAULT_SELECTED_COUNTRIES, ['CA', 'US', 'AU'])
  assert.deepEqual(normalizeCountries([]), ['CA', 'US', 'AU'])
  assert.deepEqual(normalizeCountries(['au', 'us', 'ca', 'CA', 'FR']), ['CA', 'US', 'AU'])
  assert.deepEqual(normalizeCountries(['AU']), ['AU'])
  assert.equal(countriesParam(['AU', 'US', 'CA']), 'CA,US,AU')
  assert.equal(countriesParam(['AU', 'CA']), 'CA,AU')
  assert.equal(countriesParam(['US']), 'US')
  assert.deepEqual(toggleCountry(['CA', 'US', 'AU'], 'CA'), ['US', 'AU'])
  assert.deepEqual(toggleCountry(['US', 'AU'], 'CA'), ['CA', 'US', 'AU'])
  assert.deepEqual(toggleCountry(['AU'], 'AU'), ['AU']) // 至少选一
  assert.deepEqual(toggleCountry(['CA'], 'FR'), ['CA'])
  assert.deepEqual(COUNTRIES.map(c => [c.code, c.name, c.english, c.assignment]), [
    ['CA', '加拿大', 'Canada', 'selected'],
    ['US', '美国', 'United States', 'random'],
    ['AU', '澳大利亚', 'Australia', 'random'],
  ])
  // Accounts 添加/注册下拉共用 COUNTRY_OPTIONS，自动含 AU
  assert.deepEqual(COUNTRY_OPTIONS, [
    { label: '加拿大 CA', value: 'CA' },
    { label: '美国 US', value: 'US' },
    { label: '澳大利亚 AU', value: 'AU' },
  ])
  assert.equal(countryLabel('au'), '澳大利亚 AU')
  assert.equal(countryLabel('us'), '美国 US')
  assert.equal(countryLabel('GB'), 'GB') // 未知国家不误标
  assert.equal(isRandomCountry('CA'), false)
  assert.equal(isRandomCountry('US'), true)
  assert.equal(isRandomCountry('au'), true)
  assert.equal(isRandomCountry('GB'), false)
  assert.equal(assignmentForCountry('AU'), 'random')
  assert.equal(assignmentForCountry('GB'), undefined)
})

test('random assignment semantics: empty phone, order payload, and keys do not collide', () => {
  const ca = { phone_number: '16135550142', phone_display: '+1 6135550142', country_code: 'CA', assignment: 'selected' }
  const us = { phone_number: '', phone_display: '随机分配', country_code: 'US', assignment: 'random' }
  const au = { phone_number: '', phone_display: '随机分配', country_code: 'AU', assignment: 'random' }
  assert.equal(candidateAssignment(ca), 'selected')
  assert.equal(candidateAssignment(us), 'random')
  assert.equal(isRandomCandidate(au), true)
  assert.equal(isRandomCandidate(ca), false)
  // 下单：随机传空字符串，CA 传具体号码
  assert.equal(orderPhoneNumber(us), '')
  assert.equal(orderPhoneNumber(au), '')
  assert.equal(orderPhoneNumber(ca), '16135550142')
  // US/AU 随机项号码同为空，key 仍不撞；与具体号码也不撞
  assert.notEqual(candidateKey(us), candidateKey(au))
  assert.notEqual(candidateKey(us), candidateKey(ca))
  assert.equal(candidateKey(us), 'US:random:random')
  assert.equal(candidateKey(au), 'AU:random:random')
  // 缺 assignment 时：空号码视为随机，有具体号码视为挑选（兼容旧后端）
  assert.equal(candidateAssignment({ phone_number: '', country_code: 'AU' }), 'random')
  assert.equal(candidateAssignment({ phone_number: '12125550184', country_code: 'US' }), 'selected')
  assert.equal(orderPhoneNumber({ phone_number: '12125550184', country_code: 'US' }), '12125550184')
  assert.equal(RANDOM_SUMMARY, '随机分配（支付后确认）')
})

test('candidate grouping keeps CA/US/AU, random batches, partial errors, and zero-count groups', () => {
  const items = [
    { phone_number: '16135550142', phone_display: '+1 6135550142', country_code: 'CA', assignment: 'selected' },
    { phone_number: '', phone_display: '随机分配', country_code: 'US', assignment: 'random' },
    { phone_number: '14165550117', phone_display: '+1 4165550117', country_code: 'ca', assignment: 'selected' },
    { phone_number: '', phone_display: '随机分配', country_code: 'AU', assignment: 'random' },
  ]
  const groups = groupCandidates(items, [
    { country_code: 'CA', count: 2, assignment: 'selected', error: null },
    { country_code: 'US', count: 1, available_count: 37, assignment: 'random', error: null },
    { country_code: 'AU', count: 1, available_count: 12, assignment: 'random', error: null },
  ], ['CA', 'US', 'AU'])
  assert.deepEqual(groups.map(g => [g.code, g.name, g.assignment, g.total, g.availableCount, g.items.length, g.error]), [
    ['CA', '加拿大', 'selected', 2, null, 2, null],
    ['US', '美国', 'random', 1, 37, 1, null],
    ['AU', '澳大利亚', 'random', 1, 12, 1, null],
  ])
  // partial：AU 失败时 CA/US 保留，AU 组头带错误且仍标随机
  const partial = groupCandidates(items.slice(0, 2), [
    { country_code: 'CA', count: 1, assignment: 'selected', error: null },
    { country_code: 'US', count: 1, assignment: 'random', error: null },
    { country_code: 'AU', count: 0, assignment: 'random', error: '上游超时' },
  ], ['CA', 'US', 'AU'])
  assert.equal(partial[0].items.length, 1)
  assert.equal(partial[1].items.length, 1)
  assert.deepEqual([partial[2].total, partial[2].items.length, partial[2].assignment, partial[2].error],
    [0, 0, 'random', '上游超时'])
  // 无批次信息时按候选项/国家语义推断分配方式
  const inferred = groupCandidates(items, null, ['CA', 'US', 'AU'])
  assert.deepEqual(inferred.map(g => g.assignment), ['selected', 'random', 'random'])
  assert.deepEqual(groupCandidates([], null, ['US', 'AU']).map(g => [g.code, g.assignment, g.total]),
    [['US', 'random', 0], ['AU', 'random', 0]])
  // 单选时不出现其余国家组；后端多返回的国家不丢弃
  assert.deepEqual(groupCandidates(items, null, ['AU']).map(g => g.code), ['AU', 'CA', 'US'])
  assert.deepEqual(groupCandidates([], null, ['CA']).map(g => [g.code, g.total]), [['CA', 0]])
})

test('candidate filter matches number digits and country code/name together', () => {
  const ca = { phone_number: '16135550142', phone_display: '+1 (613) 555-0142', country_code: 'CA' }
  const us = { phone_number: '12125550184', phone_display: '+1 (212) 555-0184', country_code: 'US' }
  assert.equal(candidateMatches(ca, ''), true)
  assert.equal(candidateMatches(ca, '613'), true)
  assert.equal(candidateMatches(ca, 'CA 613'), true)
  assert.equal(candidateMatches(ca, '加拿大'), true)
  assert.equal(candidateMatches(ca, 'US 613'), false)
  assert.equal(candidateMatches(us, '美国 212'), true)
  assert.equal(candidateMatches(us, 'canada'), false)
  const groups = groupCandidates([ca, us], null, ['CA', 'US'], 'us')
  assert.deepEqual(groups.map(g => [g.code, g.items.length, g.total]), [['CA', 0, 1], ['US', 1, 1]])
  assert.notEqual(candidateKey(ca), candidateKey({ ...ca, country_code: 'US' }))
  assert.equal(pickDefaultCandidate([ca, us], c => c.country_code === 'US'), us)
  assert.equal(pickDefaultCandidate([ca, us], () => false), ca)
  assert.equal(pickDefaultCandidate([], () => true), undefined)
})

test('candidate filter matches AU names and random assignment', () => {
  const ca = { phone_number: '16135550142', phone_display: '+1 (613) 555-0142', country_code: 'CA', assignment: 'selected' }
  const us = { phone_number: '', phone_display: '随机分配', country_code: 'US', assignment: 'random' }
  const au = { phone_number: '', phone_display: '随机分配', country_code: 'AU', assignment: 'random' }
  for (const q of ['AU', 'au', '澳大利亚', '澳洲', 'australia', '随机', '随机分配', 'random', 'AU 随机', '澳大利亚 随机']) {
    assert.equal(candidateMatches(au, q), true, q)
  }
  assert.equal(candidateMatches(us, '随机'), true)
  assert.equal(candidateMatches(us, '美国 随机'), true)
  assert.equal(candidateMatches(ca, '随机'), false)
  assert.equal(candidateMatches(ca, '澳大利亚'), false)
  assert.equal(candidateMatches(au, '613'), false)
  const randomOnly = groupCandidates([ca, us, au], null, ['CA', 'US', 'AU'], '随机')
  assert.deepEqual(randomOnly.map(g => [g.code, g.items.length]), [['CA', 0], ['US', 1], ['AU', 1]])
  const auOnly = groupCandidates([ca, us, au], null, ['CA', 'US', 'AU'], '澳大利亚')
  assert.deepEqual(auOnly.map(g => [g.code, g.items.length]), [['CA', 0], ['US', 0], ['AU', 1]])
})

test('random item with unknown price and no packages is selectable and orderable', () => {
  const us = { phone_number: '', phone_display: '随机分配', country_code: 'US', assignment: 'random', buy_price: null, packages: [] }
  const au = { phone_number: '', phone_display: '随机分配', country_code: 'AU', assignment: 'random', buy_price: null }
  const caNoPkg = { phone_number: '16135550142', country_code: 'CA', assignment: 'selected', buy_price: 5, packages: [] }
  const caBought = { phone_number: '14165550117', country_code: 'CA', assignment: 'selected', buy_price: 5,
    packages: [{ id: 'p1', buy_price: 5, already_bought: true }] }
  const ca = { phone_number: '16045550199', country_code: 'CA', assignment: 'selected', buy_price: 5,
    packages: [{ id: 'p2', buy_price: 5 }, { id: 'p3', buy_price: null }] }
  // 价格未知：null/undefined/NaN/0/负数都不显示 $0
  for (const v of [null, undefined, Number.NaN, 0, -1, Number.POSITIVE_INFINITY]) {
    assert.equal(isKnownPrice(v), false, String(v))
    assert.equal(priceLabel(v, n => `$${n}`), PRICE_UNKNOWN_LABEL)
  }
  assert.equal(PRICE_UNKNOWN_LABEL, '价格以支付页为准')
  assert.equal(priceLabel(4.5, n => `$${n}`), '$4.5')
  assert.equal(RANDOM_CARD_TITLE, '随机分配 · 购买后随机分配号码')
  // 无套餐随机项：可选、可下单、套餐文案以支付页为准、package_id 省略
  for (const random of [us, au]) {
    assert.equal(hasBuyablePackage(random), false)
    assert.equal(isOrderableCandidate(random), true)
    assert.equal(canOrderCandidate(random, ''), true)
    assert.equal(canOrderCandidate(random, undefined), true)
    assert.equal(orderPackageId(random, ''), undefined)
    assert.equal(packageSummaryLabel(random), PACKAGE_UNKNOWN_LABEL)
  }
  assert.equal(PACKAGE_UNKNOWN_LABEL, '套餐以支付页为准')
  // 挑选项无可购套餐仍不可下单；选中可购套餐才可下单并传 package_id
  assert.equal(isOrderableCandidate(caNoPkg), false)
  assert.equal(canOrderCandidate(caNoPkg, ''), false)
  assert.equal(canOrderCandidate(caBought, 'p1'), false)
  assert.equal(packageSummaryLabel(caNoPkg), '暂无可购买套餐')
  assert.equal(canOrderCandidate(ca, ''), false)
  assert.equal(canOrderCandidate(ca, 'p2'), true)
  assert.equal(orderPackageId(ca, 'p2'), 'p2')
  assert.equal(orderPackageId(ca, 'missing'), undefined)
  assert.equal(packageSummaryLabel(ca), '2 个可选套餐')
  assert.equal(canOrderCandidate(null, 'p2'), false)
  // 默认选中跳过不可购 CA，落到无套餐随机项
  assert.equal(pickDefaultCandidate([caNoPkg, us], isOrderableCandidate), us)
})

test('legacy random-assignment error degrades to a random card, true failures stay errors', () => {
  const notice = '美国 US：将为用户随机分配号码'
  assert.equal(isRandomAssignmentNotice(notice), true)
  assert.equal(isRandomAssignmentNotice('将为用户随机分配号码'), true)
  assert.equal(isRandomAssignmentNotice('随机分配失败：上游超时'), false)
  assert.equal(isRandomAssignmentNotice('上游超时'), false)
  assert.equal(isRandomAssignmentNotice(''), false)
  assert.equal(isRandomAssignmentNotice(null), false)
  const ca = { phone_number: '16135550142', country_code: 'CA', assignment: 'selected', packages: [{ id: 'p1' }] }
  const batches = [
    { country_code: 'CA', count: 1, assignment: 'selected', error: null },
    { country_code: 'US', count: 0, assignment: 'random', error: notice },
    { country_code: 'AU', count: 0, assignment: 'random', error: '澳大利亚 AU：将为用户随机分配号码' },
  ]
  // 旧后端没给候选项：US/AU 都需要补随机卡
  assert.deepEqual(randomFallbackCountries([ca], batches, ['CA', 'US', 'AU']), ['US', 'AU'])
  // 已有随机项时不重复补卡；未选国家不补；真失败不补
  const us = { phone_number: '', country_code: 'US', assignment: 'random', buy_price: null, packages: [] }
  assert.deepEqual(randomFallbackCountries([ca, us], batches, ['CA', 'US', 'AU']), ['AU'])
  assert.deepEqual(randomFallbackCountries([ca], batches, ['CA', 'US']), ['US'])
  assert.deepEqual(randomFallbackCountries([ca], [
    { country_code: 'US', count: 0, assignment: 'random', error: '上游超时' },
  ], ['US']), [])
  // 分组层同样吞掉提示 error（不显示红色失败），真失败保留
  const groups = groupCandidates([ca, us], batches, ['CA', 'US', 'AU'])
  assert.deepEqual(groups.map(g => [g.code, g.error, g.assignment]), [
    ['CA', null, 'selected'], ['US', null, 'random'], ['AU', null, 'random'],
  ])
  const failed = groupCandidates([ca], [
    { country_code: 'CA', count: 1, assignment: 'selected', error: null },
    { country_code: 'US', count: 0, assignment: 'random', error: '上游超时' },
    { country_code: 'AU', count: 0, assignment: 'random', error: '随机分配失败：上游不可用' },
  ], ['CA', 'US', 'AU'])
  assert.deepEqual(failed.map(g => g.error), [null, '上游超时', '随机分配失败：上游不可用'])
  // 补卡后 total 至少覆盖实际候选项（后端 count=0 也不显示 0）
  const supplemented = groupCandidates([ca, us], batches, ['CA', 'US'])
  assert.equal(supplemented[1].total, 1)
})

const {
  buildUrl, requestKey, shouldRetry, retryDelayMs,
  isFresh, cachePrefixesForMutation, keyMatchesPrefixes,
} = loadPureModule('api/httpCore')

test('buildUrl skips empty params, expands arrays and respects existing query', () => {
  assert.equal(buildUrl('/admin/orders', { page: 1, status: undefined, q: null }), '/admin/orders?page=1')
  assert.equal(buildUrl('/x?countries=CA', { page: 2 }), '/x?countries=CA&page=2')
  assert.equal(buildUrl('/x', { tag: ['a', 'b'], ok: false }), '/x?tag=a&tag=b&ok=false')
  assert.equal(buildUrl('/x', {}), '/x')
  assert.equal(buildUrl('/x'), '/x')
  assert.equal(requestKey('get', '/x?page=1'), 'GET /x?page=1')
})

test('only idempotent GET gateway failures retry, writes and 429 never do', () => {
  assert.equal(shouldRetry('GET', 503, 0), true)
  assert.equal(shouldRetry('GET', 0, 1), true)
  assert.equal(shouldRetry('GET', 503, 2), false)
  assert.equal(shouldRetry('POST', 503, 0), false)
  assert.equal(shouldRetry('DELETE', 0, 0), false)
  assert.equal(shouldRetry('GET', 429, 0), false)
  assert.equal(shouldRetry('GET', 400, 0), false)
  assert.equal(shouldRetry('GET', 500, 0), false)
  assert.ok(retryDelayMs(0, () => 0) >= 175 && retryDelayMs(0, () => 1) <= 350)
  assert.ok(retryDelayMs(10, () => 1) <= 4000)
})

test('retry-after parsing and cache freshness/prefix invalidation', () => {
  assert.equal(readRetryAfter('17'), 17)
  assert.equal(readRetryAfter('0'), 1)
  assert.equal(readRetryAfter(new Date(instant + 11_000).toUTCString(), instant), 11)
  assert.equal(readRetryAfter('broken'), null)
  assert.equal(readRetryAfter(null), null)
  assert.equal(isFresh(1000, 5000, 5999), true)
  assert.equal(isFresh(1000, 5000, 6000), false)
  assert.equal(isFresh(1000, 0, 1001), false)
  const prefixes = cachePrefixesForMutation('/admin/orders/42/cancel')
  assert.ok(keyMatchesPrefixes('GET /admin/orders?page=1', prefixes))
  assert.ok(keyMatchesPrefixes('GET /admin/orders/42', prefixes))
  assert.equal(keyMatchesPrefixes('GET /admin/accounts', prefixes), false)
  assert.equal(keyMatchesPrefixes('GET /admin/orders-archive', prefixes), false)
})

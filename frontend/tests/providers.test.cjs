const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { resolve } = require('node:path')
const { test } = require('node:test')
const ts = require('typescript')

// Exercise provider pure logic under Node without a Vite/runtime dependency.
function loadPureModule(relativePath) {
  const source = readFileSync(resolve(__dirname, '../src', relativePath), 'utf8')
  const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } })
  const exports = {}
  Function('exports', outputText)(exports)
  return exports
}

const {
  buildAddAccountPayload, capabilityLabel, capabilityLabels, fieldsForMode,
  groupByProvider, initialFieldValues, providerCountries, providerDisplayName,
  providerFilterOptions, providerIdOf, providerModes, validateFieldValues,
  validateProxyChoice,
} = loadPureModule('utils/providers.ts')
const {
  countriesParam, countryLabel, groupCandidates, normalizeCountries,
  randomFallbackCountries, toggleCountry,
} = loadPureModule('utils/candidates.ts')

const field = (overrides) => ({
  name: 'x', label: 'X', type: 'text', required: false,
  modes: ['manual', 'auto'], required_modes: [], placeholder: '', help: '',
  secret: false, options: [], ...overrides,
})

const kitesim = {
  id: 'kitesim', name: 'KiteSim', description: 'desc', version: '1',
  countries: [
    { code: 'CA', name: '加拿大', assignment: 'selected' },
    { code: 'US', name: '美国', assignment: 'random' },
    { code: 'AU', name: '澳大利亚', assignment: 'random' },
  ],
  capabilities: ['auto_register', 'manual_account', 'buy', 'future_cap'],
  modes: ['auto', 'manual'],
  account_fields: [
    field({ name: 'email', label: '邮箱', type: 'email', modes: ['manual'], required_modes: ['manual'], placeholder: 'name@example.com', help: '已有账号邮箱' }),
    field({ name: 'password', label: '密码', type: 'password', secret: true, required_modes: ['manual'], help: '自动注册留空随机生成' }),
    field({ name: 'invite', label: '邀请码', modes: ['auto'] }),
    field({ name: 'country', label: '默认国家', type: 'select', options: [
      { value: 'CA', label: '加拿大 CA' }, { value: 'US', label: '美国 US' },
    ] }),
    field({ name: 'note', label: '备注', modes: ['manual'] }),
    field({ name: 'api_key', label: 'API Key', secret: true, modes: ['manual'] }),
  ],
  enabled: true, accounts_count: 3, numbers_count: 2, orders_count: 5,
}
const other = {
  ...kitesim, id: 'other', name: 'Other', enabled: false,
  countries: [{ code: 'GB', name: '英国', assignment: 'random' }],
  modes: ['manual'], capabilities: ['manual_account'],
}

test('provider id falls back to kitesim and display name falls back to id', () => {
  assert.equal(providerIdOf({ provider: 'other' }), 'other')
  assert.equal(providerIdOf({ provider: '  ' }), 'kitesim')
  assert.equal(providerIdOf(null), 'kitesim')
  assert.equal(providerDisplayName([kitesim], 'kitesim'), 'KiteSim')
  assert.equal(providerDisplayName([kitesim], 'ghost'), 'ghost')
  assert.equal(providerDisplayName([], ''), 'kitesim')
})

test('capability labels translate known and keep unknown', () => {
  assert.equal(capabilityLabel('auto_register'), '自动注册')
  assert.equal(capabilityLabel('future_cap'), 'future_cap')
  assert.deepEqual(capabilityLabels(kitesim), ['自动注册', '手动添加', '购买', 'future_cap'])
})

test('provider modes only expose auto/manual in stable order', () => {
  assert.deepEqual(providerModes(kitesim), ['auto', 'manual'])
  assert.deepEqual(providerModes({ modes: ['manual', 'weird'] }), ['manual'])
  assert.deepEqual(providerModes(null), [])
})

test('filter options include disabled providers and keep unknown selection visible', () => {
  assert.deepEqual(providerFilterOptions([kitesim, other]), [
    { value: '', label: '全部上游' },
    { value: 'kitesim', label: 'KiteSim' },
    { value: 'other', label: 'Other（已停用）' },
  ])
  assert.deepEqual(providerFilterOptions([kitesim], 'ghost').at(-1),
    { value: 'ghost', label: 'ghost' })
})

test('groupByProvider orders by declaration, keeps row order, unknown last', () => {
  const rows = [
    { id: 1, provider: 'other' }, { id: 2, provider: 'kitesim' },
    { id: 3 }, { id: 4, provider: 'ghost' }, { id: 5, provider: 'other' },
  ]
  const groups = groupByProvider(rows, [kitesim, other])
  assert.deepEqual(groups.map((g) => [g.providerId, g.name, g.enabled, g.items.map((r) => r.id)]), [
    ['kitesim', 'KiteSim', true, [2, 3]],
    ['other', 'Other', false, [1, 5]],
    ['ghost', 'ghost', null, [4]],
  ])
  assert.deepEqual(groupByProvider([], [kitesim]), [])
})

test('provider countries normalize codes, dedupe and coerce assignment', () => {
  assert.deepEqual(providerCountries({
    countries: [
      { code: ' gb ', name: '英国', assignment: 'random' },
      { code: 'GB', name: 'dup', assignment: 'selected' },
      { code: 'FR', name: '', assignment: 'weird' },
      { code: '', name: 'empty', assignment: 'selected' },
    ],
  }), [
    { code: 'GB', name: '英国', assignment: 'random' },
    { code: 'FR', name: 'FR', assignment: 'selected' },
  ])
  assert.deepEqual(providerCountries(null), [])
})

test('fieldsForMode filters by mode and maps declaration to controls', () => {
  const manual = fieldsForMode(kitesim, 'manual')
  assert.deepEqual(manual.map((f) => f.name), ['email', 'password', 'country', 'note', 'api_key'])
  const email = manual[0]
  assert.deepEqual(
    [email.control, email.required, email.secret, email.placeholder, email.help, email.autocomplete],
    ['email', true, false, 'name@example.com', '已有账号邮箱', 'email'])
  // secret fields render as password even when declared type is text
  const apiKey = manual.at(-1)
  assert.deepEqual([apiKey.control, apiKey.secret, apiKey.autocomplete],
    ['password', true, 'new-password'])
  const auto = fieldsForMode(kitesim, 'auto')
  assert.deepEqual(auto.map((f) => [f.name, f.required]),
    [['password', false], ['invite', false], ['country', false]])
})

test('field mapping falls back for unknown type and select without options', () => {
  const descriptors = fieldsForMode({
    account_fields: [
      field({ name: 'a', type: 'number' }),
      field({ name: 'b', type: 'select', options: [] }),
      field({ name: 'c', type: 'textarea', required: true }),
    ],
  }, 'manual')
  assert.deepEqual(descriptors.map((f) => [f.control, f.required]),
    [['text', false], ['text', false], ['textarea', true]])
})

test('initial values default select to first option, others empty', () => {
  assert.deepEqual(initialFieldValues(fieldsForMode(kitesim, 'manual')), {
    email: '', password: '', country: 'CA', note: '', api_key: '',
  })
})

test('field validation covers required, select range and email shape', () => {
  const manual = fieldsForMode(kitesim, 'manual')
  assert.equal(validateFieldValues(manual, { email: '', password: 'x' }), '请填写邮箱。')
  assert.equal(validateFieldValues(manual, { email: 'not-an-email', password: 'x' }),
    '邮箱格式不正确。')
  assert.equal(validateFieldValues(manual,
    { email: 'a@b.c', password: 'x', country: 'FR' }), '默认国家取值不合法，请重新选择。')
  assert.equal(validateFieldValues(manual,
    { email: 'a@b.c', password: 'x', country: '' }), '')
  // auto password is optional (random when empty)
  assert.equal(validateFieldValues(fieldsForMode(kitesim, 'auto'), {}), '')
})

test('proxy choice validation requires a proxy only for specified', () => {
  assert.equal(validateProxyChoice('none', ''), '')
  assert.equal(validateProxyChoice('random', ''), '')
  assert.match(validateProxyChoice('specified', ''), /请选择要绑定的代理/)
  assert.match(validateProxyChoice('specified', 'abc'), /代理选择无效/)
  assert.equal(validateProxyChoice('specified', '7'), '')
})

test('add payload manual: top-level fields, extras in fields, specified proxy', () => {
  const payload = buildAddAccountPayload({
    providerId: 'kitesim', mode: 'manual',
    descriptors: fieldsForMode(kitesim, 'manual'),
    values: {
      email: ' a@b.c ', password: ' pw ', country: 'US', note: ' 备注 ', api_key: 'secret-key',
    },
    count: 1, tryLogin: false, proxyMode: 'specified', proxyId: '7',
  })
  assert.deepEqual(payload, {
    provider: 'kitesim', mode: 'manual', proxy_mode: 'specified', proxy_id: 7,
    try_login: false, email: 'a@b.c', password: ' pw ', country: 'US', note: '备注',
    fields: { api_key: 'secret-key' },
  })
})

test('add payload auto: count, empty optionals omitted, random proxy carries no id', () => {
  const payload = buildAddAccountPayload({
    providerId: 'kitesim', mode: 'auto',
    descriptors: fieldsForMode(kitesim, 'auto'),
    values: { password: '', invite: ' INV ', country: 'CA' },
    count: 3, tryLogin: true, proxyMode: 'random', proxyId: '9',
  })
  assert.deepEqual(payload, {
    provider: 'kitesim', mode: 'auto', proxy_mode: 'random',
    count: 3, invite: 'INV', country: 'CA',
  })
  const direct = buildAddAccountPayload({
    providerId: 'other', mode: 'manual', descriptors: [], values: {},
    count: 1, tryLogin: true, proxyMode: 'none', proxyId: '9',
  })
  assert.deepEqual(direct, {
    provider: 'other', mode: 'manual', proxy_mode: 'none', try_login: true,
  })
})

test('candidate country logic generalizes to provider-declared countries', () => {
  const declared = providerCountries(other) // GB random only
  assert.deepEqual(normalizeCountries([], declared), ['GB'])
  assert.deepEqual(normalizeCountries(['CA', 'GB'], declared), ['GB'])
  assert.deepEqual(normalizeCountries([], []), [])
  assert.deepEqual(toggleCountry(['GB'], 'GB', declared), ['GB'])
  assert.equal(countriesParam(['gb'], declared), 'GB')
  assert.equal(countryLabel('GB', declared), '英国 GB')
  const groups = groupCandidates(
    [{ phone_number: '', phone_display: '随机分配', country_code: 'GB', assignment: 'random', packages: [] }],
    null, ['GB'], '', declared)
  assert.deepEqual(groups.map((g) => [g.code, g.name, g.assignment, g.total]),
    [['GB', '英国', 'random', 1]])
  assert.deepEqual(randomFallbackCountries([], [
    { country_code: 'GB', assignment: 'random', error: '将为用户随机分配号码' },
  ], ['GB'], declared), ['GB'])
  // defaults unchanged without a declaration
  assert.deepEqual(normalizeCountries([]), ['CA', 'US', 'AU'])
})

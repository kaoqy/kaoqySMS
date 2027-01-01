const assert = require('node:assert/strict')
const { readFileSync } = require('node:fs')
const { resolve } = require('node:path')
const { test } = require('node:test')
const ts = require('typescript')

// Exercise the settings pure-logic module under Node without a Vite/runtime dependency.
function loadPureModule(name) {
  const source = readFileSync(resolve(__dirname, '../src', `${name}.ts`), 'utf8')
  const { outputText } = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS } })
  const exports = {}
  Function('exports', outputText)(exports)
  return exports
}

const {
  emptySettings, parseSmsNumberIds, savedNumberIds, tokenMask, validAdminChat,
  telegramBotUrl, canTestTelegram, parseSettings, buildValues, hasUnusableSecret,
  validateSettingsForm, clearedAfterSave, isCallbackInsecure, oauthCallbackUrl, redactSecret,
} = loadPureModule('utils/settingsForm')

const noSecrets = { mail_admin_password: false, nodeloc_oauth_client_secret: false, cf_turnstile_secret: false }
const form = (patch = {}) => ({ ...emptySettings(), ...patch })

test('parseSmsNumberIds parses, dedupes and sorts #ID text', () => {
  assert.deepEqual(parseSmsNumberIds(''), [])
  assert.deepEqual(parseSmsNumberIds('  '), [])
  assert.deepEqual(parseSmsNumberIds('#12, #34'), [12, 34])
  assert.deepEqual(parseSmsNumberIds('34 12，34、#7'), [7, 12, 34])
  assert.deepEqual(parseSmsNumberIds('#1'), [1])
})

test('parseSmsNumberIds rejects invalid ids and overflow', () => {
  for (const bad of ['0', '#0', '-3', '1.5', 'abc', '#', '12a', '# 12x', '9007199254740993']) {
    assert.equal(parseSmsNumberIds(bad), null, bad)
  }
  const twoHundred = Array.from({ length: 200 }, (_, i) => i + 1).join(',')
  assert.equal(parseSmsNumberIds(twoHundred).length, 200)
  assert.equal(parseSmsNumberIds(`${twoHundred},201`), null)
  // duplicates do not count towards the cap
  assert.equal(parseSmsNumberIds(`${twoHundred},1,2`).length, 200)
})

test('savedNumberIds round-trips and filters junk', () => {
  assert.equal(savedNumberIds([12, 34]), '#12, #34')
  assert.equal(savedNumberIds([]), '')
  assert.equal(savedNumberIds(undefined), '')
  assert.equal(savedNumberIds('12'), '')
  assert.equal(savedNumberIds([0, -1, 1.5, '3', null, 5]), '#5')
  assert.deepEqual(parseSmsNumberIds(savedNumberIds([34, 12])), [12, 34])
})

test('validAdminChat accepts numeric ids and @channel names only', () => {
  assert.equal(validAdminChat('-1001234567890'), true)
  assert.equal(validAdminChat('123456789'), true)
  assert.equal(validAdminChat('@signal_desk'), true)
  for (const bad of ['', '0', '0123', '@abc', '@1abcde', 'abc', '-0', '12.3', String(2 ** 52)]) {
    assert.equal(validAdminChat(bad), false, bad)
  }
})

test('tokenMask only passes through server-masked values', () => {
  assert.equal(tokenMask(''), '')
  assert.equal(tokenMask(undefined), '')
  assert.equal(tokenMask(123), '')
  assert.equal(tokenMask('******'), '******')
  assert.equal(tokenMask('1234******wxyz'), '1234******wxyz')
  assert.equal(tokenMask('123456:real-token-value'), '••••••••')
})

test('telegramBotUrl and canTestTelegram follow saved state', () => {
  assert.equal(telegramBotUrl(' signal_desk_bot '), 'https://t.me/signal_desk_bot')
  assert.equal(telegramBotUrl('@signal_desk_bot'), '')
  assert.equal(telegramBotUrl(''), '')
  const saved = form({ tg_enabled: true, tg_chat_id: ' -100123 ' })
  assert.equal(canTestTelegram(saved, '••••••••'), true)
  assert.equal(canTestTelegram(saved, ''), false)
  assert.equal(canTestTelegram(form({ tg_enabled: false, tg_chat_id: '-100123' }), '••••••••'), false)
  assert.equal(canTestTelegram(form({ tg_enabled: true, tg_chat_id: 'nope' }), '••••••••'), false)
})

test('buildValues keeps payload field order and omits blank/starred secrets', () => {
  const values = buildValues(form())
  assert.deepEqual(Object.keys(values), [
    'tg_enabled', 'tg_bot_username', 'tg_chat_id', 'tg_daily_report', 'tg_sms_number_ids',
    'nodeloc_oauth_enabled', 'nodeloc_oauth_issuer', 'nodeloc_oauth_client_id',
    'nodeloc_oauth_scopes', 'nodeloc_oauth_redirect_uri',
    'site_register_daily_limit', 'site_register_hourly_limit',
    'mail_provider', 'mail_base', 'mail_domain', 'sms_poll_min', 'sms_poll_max',
    'public_refresh_interval', 'cf_turnstile_enabled', 'cf_turnstile_site_key',
    'public_base_url', 'order_poll_interval', 'public_rate_limit', 'keepalive_enabled',
    'keepalive_window_start', 'keepalive_window_end', 'kitesim_trial_package_id',
    'kitesim_fallback_package_id', 'kitesim_pay_method_id', 'kitesim_min_interval_ms',
    'kitesim_max_concurrency', 'mcp_enabled', 'mcp_refresh_limit', 'mcp_refresh_interval',
    'site_api_key_limit', 'renewal_reminder_enabled',
  ])
  assert.deepEqual(values.tg_sms_number_ids, [])
  assert.equal(values.kitesim_pay_method_id, 2)
})

test('buildValues appends provided secrets in order, turnstile secret stays inline', () => {
  const values = buildValues(form({
    tg_bot_token: ' 123:abc ', mail_admin_password: ' pw ',
    nodeloc_oauth_client_secret: ' sec ', cf_turnstile_secret: ' cf ',
    tg_bot_username: ' bot_name ', tg_sms_number_ids: '#34, #12',
  }))
  assert.deepEqual(Object.keys(values).slice(-3),
    ['tg_bot_token', 'mail_admin_password', 'nodeloc_oauth_client_secret'])
  assert.equal(values.tg_bot_token, '123:abc')
  assert.equal(values.cf_turnstile_secret, 'cf')
  assert.equal(Object.keys(values).indexOf('cf_turnstile_secret'),
    Object.keys(values).indexOf('cf_turnstile_site_key') + 1)
  assert.equal(values.tg_bot_username, 'bot_name')
  assert.deepEqual(values.tg_sms_number_ids, [12, 34])
  const starred = buildValues(form({ tg_bot_token: '****', mail_admin_password: 'a*b', cf_turnstile_secret: '  ' }))
  assert.equal('tg_bot_token' in starred, false)
  assert.equal('mail_admin_password' in starred, false)
  assert.equal('cf_turnstile_secret' in starred, false)
  assert.equal(buildValues(form({ tg_sms_number_ids: 'bad' })).tg_sms_number_ids, null)
})

test('buildValues clamps numeric ranges like before', () => {
  const values = buildValues(form({
    site_register_daily_limit: -5, site_register_hourly_limit: 999999,
    public_refresh_interval: 10, mcp_refresh_limit: 0, mcp_refresh_interval: 999,
    site_api_key_limit: 0, kitesim_pay_method_id: 'x',
  }))
  assert.equal(values.site_register_daily_limit, 0)
  assert.equal(values.site_register_hourly_limit, 100000)
  assert.equal(values.public_refresh_interval, 30)
  assert.equal(values.mcp_refresh_limit, 6) // 0 falls back to default before clamping
  assert.equal(values.mcp_refresh_interval, 120)
  assert.equal(values.site_api_key_limit, 10)
  assert.equal(values.kitesim_pay_method_id, 2)
  assert.equal(buildValues(form({ public_refresh_interval: 0 })).public_refresh_interval, 40)
})

test('parseSettings coerces server values and tracks secret presence without echoing', () => {
  const parsed = parseSettings({
    tg_enabled: '1', tg_bot_token: '1234******wxyz', tg_chat_id: -100123,
    tg_sms_number_ids: [34, 12, 'x'], nodeloc_oauth_client_secret: 'hidden',
    mail_admin_password: '', cf_turnstile_secret: 'hidden', sms_poll_min: '30',
    kitesim_pay_method_id: 9, keepalive_enabled: 0, mcp_enabled: 'false',
  })
  assert.equal(parsed.form.tg_enabled, true)
  assert.equal(parsed.savedBotTokenMask, '1234******wxyz')
  assert.equal(parsed.form.tg_bot_token, '')
  assert.equal(parsed.form.tg_chat_id, '-100123')
  assert.equal(parsed.form.tg_sms_number_ids, '#34, #12')
  assert.deepEqual(parsed.secretsSet,
    { mail_admin_password: false, nodeloc_oauth_client_secret: true, cf_turnstile_secret: true })
  assert.equal(parsed.form.nodeloc_oauth_client_secret, '')
  assert.equal(parsed.form.cf_turnstile_secret, '')
  assert.equal(parsed.form.sms_poll_min, 30)
  assert.equal(parsed.form.kitesim_pay_method_id, '9')
  assert.equal(parsed.form.keepalive_enabled, false)
  assert.equal(parsed.form.mcp_enabled, false)
  // missing package ids fall back to empty, not the emptySettings defaults
  const empty = parseSettings({})
  assert.equal(empty.form.kitesim_trial_package_id, '')
  assert.equal(empty.form.nodeloc_oauth_issuer, 'https://www.nodeloc.com')
  assert.equal(empty.savedBotTokenMask, '')
})

test('validateSettingsForm passes defaults and reports each rule in order', () => {
  assert.equal(validateSettingsForm(form(), noSecrets), '')
  assert.match(validateSettingsForm(form({ tg_bot_token: 'a*b', sms_poll_max: 1 }), noSecrets), /星号/)
  assert.match(validateSettingsForm(form({ sms_poll_min: 50, sms_poll_max: 40 }), noSecrets), /最长间隔/)
  assert.match(validateSettingsForm(form({ cf_turnstile_enabled: true }), noSecrets), /Turnstile 人机验证/)
  assert.equal(validateSettingsForm(
    form({ cf_turnstile_enabled: true, cf_turnstile_site_key: 'k' }),
    { ...noSecrets, cf_turnstile_secret: true }), '')
  assert.match(validateSettingsForm(form({ public_base_url: 'https://x.com/path' }), noSecrets), /公开地址/)
  assert.match(validateSettingsForm(form({ nodeloc_oauth_issuer: 'http://www.nodeloc.com' }), noSecrets), /Issuer/)
  assert.match(validateSettingsForm(form({ nodeloc_oauth_issuer: 'https://www.nodeloc.com/sub' }), noSecrets), /Issuer/)
  assert.match(validateSettingsForm(form({ nodeloc_oauth_redirect_uri: 'ftp://x' }), noSecrets), /Issuer/)
  assert.match(validateSettingsForm(form({ nodeloc_oauth_scopes: 'profile' }), noSecrets), /Scopes/)
  assert.match(validateSettingsForm(form({ nodeloc_oauth_scopes: 'openid admin' }), noSecrets), /Scopes/)
  assert.equal(validateSettingsForm(form({ nodeloc_oauth_scopes: '' }), noSecrets), '')
  assert.match(validateSettingsForm(form({ nodeloc_oauth_enabled: true }), noSecrets), /启用 NodeLoc/)
  assert.equal(validateSettingsForm(
    form({ nodeloc_oauth_enabled: true, nodeloc_oauth_client_id: 'id' }),
    { ...noSecrets, nodeloc_oauth_client_secret: true }), '')
  assert.match(validateSettingsForm(form({ tg_bot_username: '@bot_name' }), noSecrets), /机器人用户名/)
  assert.match(validateSettingsForm(form({ tg_chat_id: 'hello' }), noSecrets), /Chat ID/)
  assert.match(validateSettingsForm(form({ tg_sms_number_ids: '#0' }), noSecrets), /私有号码/)
})

test('hasUnusableSecret, clearedAfterSave and redactSecret preserve secret handling', () => {
  assert.equal(hasUnusableSecret(form({ mail_admin_password: 'a*b' })), true)
  assert.equal(hasUnusableSecret(form({ cf_turnstile_secret: 'a*b' })), false) // as before
  const before = form({
    tg_bot_token: 'tok', tg_bot_username: ' bot_name ', tg_chat_id: ' -1 ',
    tg_sms_number_ids: '34, #12', mail_admin_password: 'pw',
    nodeloc_oauth_client_secret: 'sec', cf_turnstile_secret: 'cf',
  })
  const after = clearedAfterSave(before)
  assert.equal(after.tg_bot_token, '')
  assert.equal(after.mail_admin_password, '')
  assert.equal(after.nodeloc_oauth_client_secret, '')
  assert.equal(after.cf_turnstile_secret, 'cf') // not cleared, as before
  assert.equal(after.tg_bot_username, 'bot_name')
  assert.equal(after.tg_chat_id, '-1')
  assert.equal(after.tg_sms_number_ids, '#12, #34')
  assert.equal(before.tg_bot_token, 'tok') // input untouched
  assert.equal(redactSecret('bad tok here', 'tok'), 'bad •••••••• here')
  assert.equal(redactSecret('plain', ''), 'plain')
})

test('oauth callback helpers match the previous derivation', () => {
  assert.equal(isCallbackInsecure('http://sms.example.com/cb'), true)
  assert.equal(isCallbackInsecure('http://127.0.0.1:8000/cb'), false)
  assert.equal(isCallbackInsecure('http://localhost/cb'), false)
  assert.equal(isCallbackInsecure('https://sms.example.com/cb'), false)
  assert.equal(isCallbackInsecure(''), false)
  assert.equal(oauthCallbackUrl(form({ public_base_url: ' https://sms.example.com/ ' })),
    'https://sms.example.com/api/site/oauth/nodeloc/callback')
  assert.equal(oauthCallbackUrl(form({ nodeloc_oauth_redirect_uri: 'https://x/cb' })), 'https://x/cb')
  assert.equal(oauthCallbackUrl(form(), 'https://origin.example'),
    'https://origin.example/api/site/oauth/nodeloc/callback')
  assert.equal(oauthCallbackUrl(form()), '/api/site/oauth/nodeloc/callback')
})

test('emptySettings returns a fresh object each call', () => {
  const a = emptySettings()
  a.tg_enabled = true
  assert.equal(emptySettings().tg_enabled, false)
})

test('settings form opts out of native constraint validation', () => {
  // Existing values can exceed an input's min/max (e.g. env-configured
  // public_rate_limit=120 vs the input cap of 60); native validation would
  // silently block every save. validateSettingsForm is the authority.
  const vue = readFileSync(resolve(__dirname, '../src/views/admin/Settings.vue'), 'utf8')
  assert.match(vue, /<form[^>]*class="settings-sheet config-form"[^>]*novalidate/)
})

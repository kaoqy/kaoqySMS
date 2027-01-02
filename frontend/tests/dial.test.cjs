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

const dial = loadPureModule('utils/dial.ts')
const { capabilityLabel, fieldsForMode, buildAddAccountPayload, validateFieldValues } =
  loadPureModule('utils/providers.ts')
const { statusMeta, registerLabel } = loadPureModule('utils/labels.ts')

// 与后端 DialProvider.meta.account_fields 对齐的声明夹具。
const dialProvider = {
  id: 'dial', name: 'Dial', modes: ['manual'],
  capabilities: ['manual_account', 'sms_poll', 'sms_send', 'balance'],
  account_fields: [
    { name: 'email', label: '邮箱', type: 'email', required: false, modes: ['manual'], required_modes: ['manual'], placeholder: 'name@example.com', help: 'Dial 账号邮箱', secret: false, options: [] },
    { name: 'api_key', label: 'API Key', type: 'password', required: false, modes: ['manual'], required_modes: ['manual'], placeholder: 'sk_live_...', help: 'Dial 控制台创建的 API Key（加密保存）', secret: true, options: [] },
    { name: 'note', label: '备注', type: 'text', required: false, modes: ['manual'], required_modes: [], placeholder: '', help: '', secret: false, options: [] },
  ],
}

test('dial manual fields render email + masked secret api_key + note', () => {
  const fields = fieldsForMode(dialProvider, 'manual')
  assert.deepEqual(fields.map((f) => f.name), ['email', 'api_key', 'note'])
  const key = fields.find((f) => f.name === 'api_key')
  assert.equal(key.control, 'password')
  assert.equal(key.secret, true)
  assert.equal(key.required, true)
  assert.equal(key.autocomplete, 'new-password')
  assert.equal(fields[0].control, 'email')
  assert.equal(validateFieldValues(fields, { email: 'a@b.co', api_key: '', note: '' }), '请填写API Key。')
  assert.equal(validateFieldValues(fields, { email: 'a@b.co', api_key: 'sk_live_x', note: '' }), '')
})

test('dial manual payload puts api_key in fields, email/note top-level', () => {
  const fields = fieldsForMode(dialProvider, 'manual')
  const payload = buildAddAccountPayload({
    providerId: 'dial', mode: 'manual', descriptors: fields,
    values: { email: ' a@b.co ', api_key: 'sk_live_x', note: '主号' },
    count: 1, tryLogin: true, proxyMode: 'none', proxyId: '',
  })
  assert.equal(payload.provider, 'dial')
  assert.equal(payload.email, 'a@b.co')
  assert.equal(payload.note, '主号')
  assert.deepEqual(payload.fields, { api_key: 'sk_live_x' })
  assert.equal(payload.try_login, true)
})

test('sms_send capability has Chinese label', () => {
  assert.equal(capabilityLabel('sms_send'), '发送短信')
  assert.equal(capabilityLabel('sms_poll'), '短信轮询')
})

test('dial pending register states have Chinese labels', () => {
  assert.equal(registerLabel('dial_pending_coupon'), '待 coupon（注册暂停）')
  assert.equal(registerLabel('dial_awaiting_email_code'), '待邮箱验证码')
  assert.equal(registerLabel('dial_awaiting_phone'), '待绑定手机号')
  assert.equal(registerLabel('dial_awaiting_sms_code'), '待短信验证码')
  assert.equal(statusMeta('dial_pending_coupon').tone, 'warn')
})

test('guided state machine maps pending states and next_step', () => {
  assert.equal(dial.dialStepForRegisterState('dial_pending_coupon'), 'coupon')
  assert.equal(dial.dialStepForRegisterState('dial_awaiting_email_code'), 'verify_email')
  assert.equal(dial.dialStepForRegisterState('dial_awaiting_phone'), 'register_number')
  assert.equal(dial.dialStepForRegisterState('dial_awaiting_sms_code'), 'verify_number')
  assert.equal(dial.dialStepForRegisterState('logged_in'), null)
  assert.equal(dial.dialRegisterProgress('dial_awaiting_phone'), 3)
  assert.equal(dial.dialRegisterProgress('none'), 0)
  assert.equal(dial.isDialPending({ provider: 'dial', register_state: 'dial_awaiting_phone' }), true)
  assert.equal(dial.isDialPending({ provider: 'kitesim', register_state: 'dial_awaiting_phone' }), false)
  assert.equal(dial.isDialPending({ provider: 'dial', register_state: 'logged_in' }), false)
  // 403 暂停：next_step=coupon 留在第一步
  assert.equal(dial.dialNextStep({ next_step: 'coupon', register_state: 'dial_pending_coupon' }, 'coupon'), 'coupon')
  assert.equal(dial.dialNextStep({ next_step: 'verify_email', register_state: 'dial_awaiting_email_code' }, 'coupon'), 'verify_email')
  assert.equal(dial.dialNextStep({ next_step: 'done', register_state: 'logged_in' }, 'verify_number'), 'done')
  // next_step 缺失时按 register_state 推导，未知时停留当前步
  assert.equal(dial.dialNextStep({ register_state: 'dial_awaiting_sms_code' }, 'register_number'), 'verify_number')
  assert.equal(dial.dialNextStep({}, 'verify_email'), 'verify_email')
})

test('guided validation: email, code, E.164 phone', () => {
  assert.equal(dial.validateGuidedEmail(''), '请填写邮箱。')
  assert.match(dial.validateGuidedEmail('nope'), /格式不正确/)
  assert.equal(dial.validateGuidedEmail('a@b.co'), '')
  assert.match(dial.validateGuidedCode(' ', '邮箱验证码'), /请填写邮箱验证码/)
  assert.equal(dial.validateGuidedCode('123456'), '')
  assert.equal(dial.normalizeE164('+86 138-0013-8000'), '+8613800138000')
  assert.equal(dial.validateE164('+8613800138000'), '')
  assert.equal(dial.validateE164('+1 (415) 555-0123'), '')
  assert.match(dial.validateE164('13800138000'), /E\.164/)
  assert.match(dial.validateE164('+0123'), /E\.164/)
  assert.deepEqual(dial.buildDialStartPayload(' a@b.co ', ''), { email: 'a@b.co' })
  assert.deepEqual(dial.buildDialStartPayload('a@b.co', ' cp1 '), { email: 'a@b.co', coupon: 'cp1' })
})

test('quota normalization, text and tone', () => {
  assert.equal(dial.normalizeQuota(null), null)
  assert.equal(dial.normalizeQuota({ used: 'x', limit: 50 }), null)
  assert.deepEqual(dial.normalizeQuota({ used: 3, limit: 50, remaining: 47 }),
    { used: 3, limit: 50, remaining: 47 })
  assert.deepEqual(dial.normalizeQuota({ used: 60, limit: 50 }),
    { used: 60, limit: 50, remaining: 0 })
  assert.equal(dial.quotaText({ used: 3, limit: 50, remaining: 47 }), '发短信配额剩余 47/50')
  assert.equal(dial.quotaText(null), '')
  assert.equal(dial.quotaTone({ used: 0, limit: 50, remaining: 50 }), 'ok')
  assert.equal(dial.quotaTone({ used: 46, limit: 50, remaining: 4 }), 'warn')
  assert.equal(dial.quotaTone({ used: 50, limit: 50, remaining: 0 }), 'bad')
  assert.match(dial.validateSmsSend('123', 'hi'), /收件号码|E\.164/)
  assert.match(dial.validateSmsSend('+14155550123', '  '), /内容/)
  assert.equal(dial.validateSmsSend('+14155550123', 'hello'), '')
})

test('dial expiry countdown: <30d warn, expired bad, unknown mute', () => {
  const now = Date.parse('2027-01-02T00:00:00+08:00')
  const in90 = dial.dialExpiryInfo('2027-04-02T00:00:00+08:00', now)
  assert.equal(in90.days, 90)
  assert.equal(in90.tone, 'ok')
  assert.equal(in90.text, '真实到期剩余 90 天')
  const in20 = dial.dialExpiryInfo('2027-01-22T00:00:00+08:00', now)
  assert.equal(in20.tone, 'warn')
  assert.equal(dial.dialExpiryInfo('2027-01-02T12:00:00+08:00', now).text, '真实到期不足 1 天')
  assert.equal(dial.dialExpiryInfo('2027-01-01T00:00:00+08:00', now).tone, 'bad')
  assert.deepEqual(dial.dialExpiryInfo(null, now), { days: null, tone: 'mute', text: '真实到期未知' })
  // 后端 days_left 优先
  assert.equal(dial.dialExpiryInfo('2027-04-02T00:00:00+08:00', now, 29).tone, 'warn')
  // 无时区按 +08:00
  assert.equal(dial.dialExpiryInfo('2027-02-01T00:00:00', now).days, 30)
})

test('dial packages and pseudo payment detection', () => {
  assert.deepEqual(dial.dialPackageInfo('dial-m2'),
    { kind: 'month', value: 2, hint: '不超过真实到期' })
  assert.equal(dial.dialPackageInfo('dial-d87').kind, 'day')
  assert.match(dial.dialPackageInfo('dial-d87').hint, /真实到期/)
  assert.equal(dial.dialPackageInfo('demo-monthly'), null)
  assert.equal(dial.dialPackageInfo('dial-m0'), null)
  assert.equal(dial.isPseudoPayUrl('dial-pseudo://abc'), true)
  assert.equal(dial.isPseudoPayUrl('https://example.test/pay'), false)
  assert.equal(dial.isDialOrder({ provider: 'dial', pay_url: null }), true)
  assert.equal(dial.isDialOrder({ provider: 'kitesim', pay_url: 'dial-pseudo://x' }), true)
  assert.equal(dial.isDialOrder({ provider: 'kitesim', pay_url: 'https://x' }), false)
  assert.match(dial.friendlyDialOrderError('所选时长结束时间超过 Dial 号码真实到期'), /改选更短/)
  assert.equal(dial.friendlyDialOrderError('其他错误'), '其他错误')
  assert.equal(dial.smsDirectionLabel('outbound'), '已发送')
  assert.equal(dial.smsDirectionLabel('inbound'), '已接收')
  assert.equal(dial.smsDirectionLabel(undefined), '已接收')
})

test('public number detail auto-refetches while backend refreshing', () => {
  const source = readFileSync(
    resolve(__dirname, '../src/views/public/NumberDetail.vue'), 'utf8')
  // 后台刷新在途时短间隔重拉，完成后按 next_refresh_after 继续守候，
  // 否则短信已入库页面也不显示（用户实测抓不到）。
  assert.match(source, /data\.refreshing \? 3 : \(data\.next_refresh_after/)
  assert.match(source, /scheduleSms\(15\)/)
  assert.match(source, /clearTimeout\(smsTimer\)/)
  assert.doesNotMatch(source, /稍后重新打开即可看到更新/)
})

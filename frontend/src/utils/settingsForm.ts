// 管理员设置表单纯逻辑（无框架依赖，settings 测试直接加载）：模型/解析/序列化/校验。
// Settings.vue 只做状态编排与请求；改动时注意 payload 字段顺序与校验顺序语义。

export interface SettingsForm {
  tg_enabled: boolean; tg_bot_token: string; tg_bot_username: string; tg_chat_id: string
  tg_daily_report: boolean; tg_sms_number_ids: string // 表单文本，buildValues 序列化为 number[]
  nodeloc_oauth_enabled: boolean; nodeloc_oauth_issuer: string; nodeloc_oauth_client_id: string
  nodeloc_oauth_client_secret: string; nodeloc_oauth_scopes: string; nodeloc_oauth_redirect_uri: string
  site_register_daily_limit: number; site_register_hourly_limit: number
  mail_provider: string; mail_base: string; mail_admin_password: string; mail_domain: string
  sms_poll_min: number; sms_poll_max: number; public_refresh_interval: number
  cf_turnstile_enabled: boolean; cf_turnstile_site_key: string; cf_turnstile_secret: string
  public_base_url: string; order_poll_interval: number; public_rate_limit: number
  keepalive_enabled: boolean; keepalive_window_start: string; keepalive_window_end: string
  kitesim_trial_package_id: string; kitesim_fallback_package_id: string; kitesim_pay_method_id: string
  kitesim_min_interval_ms: number; kitesim_max_concurrency: number
  mcp_enabled: boolean; mcp_refresh_limit: number; mcp_refresh_interval: number
  site_api_key_limit: number; renewal_reminder_enabled: boolean
}

export interface SecretsSet {
  mail_admin_password: boolean; nodeloc_oauth_client_secret: boolean; cf_turnstile_secret: boolean
}

export function emptySettings(): SettingsForm {
  return {
    tg_enabled: false, tg_bot_token: '', tg_bot_username: '', tg_chat_id: '',
    tg_daily_report: false, tg_sms_number_ids: '',
    nodeloc_oauth_enabled: false, nodeloc_oauth_issuer: 'https://www.nodeloc.com',
    nodeloc_oauth_client_id: '', nodeloc_oauth_client_secret: '',
    nodeloc_oauth_scopes: 'openid profile email', nodeloc_oauth_redirect_uri: '',
    site_register_daily_limit: 0, site_register_hourly_limit: 0,
    mail_provider: 'cf_admin_api', mail_base: '', mail_admin_password: '', mail_domain: '',
    sms_poll_min: 25, sms_poll_max: 45, public_refresh_interval: 40,
    cf_turnstile_enabled: false, cf_turnstile_site_key: '', cf_turnstile_secret: '',
    public_base_url: '', order_poll_interval: 10, public_rate_limit: 6,
    keepalive_enabled: true, keepalive_window_start: '02:00', keepalive_window_end: '06:00',
    kitesim_trial_package_id: '1958014808238002177', kitesim_fallback_package_id: '1958014854161436673',
    kitesim_pay_method_id: '2', kitesim_min_interval_ms: 300, kitesim_max_concurrency: 2,
    mcp_enabled: true, mcp_refresh_limit: 6, mcp_refresh_interval: 10,
    site_api_key_limit: 10, renewal_reminder_enabled: true,
  }
}

/** 解析「#12, #34」式文本为去重升序 ID 数组；任一无效或超过 200 个返回 null。 */
export function parseSmsNumberIds(text: string): number[] | null {
  const ids = new Set<number>()
  for (const part of text.split(/[\s,，、]+/).filter(Boolean)) {
    if (!/^#?[1-9]\d*$/.test(part)) return null
    const value = Number(part.replace(/^#/, ''))
    if (!Number.isSafeInteger(value)) return null
    ids.add(value)
    if (ids.size > 200) return null
  }
  return Array.from(ids).sort((a, b) => a - b)
}

/** 服务端保存的 ID 数组回填为表单文本，过滤掉非正安全整数。 */
export function savedNumberIds(value: unknown): string {
  if (!Array.isArray(value)) return ''
  return value.filter(id => typeof id === 'number' && Number.isSafeInteger(id) && id > 0)
    .map(id => `#${id}`).join(', ')
}

/** Bot Token 只展示服务端给的脱敏值；非脱敏形态一律打码，空值为空。 */
export function tokenMask(value: unknown): string {
  if (typeof value !== 'string' || !value) return ''
  return /^(?:\*+|[A-Za-z0-9:_-]{4}\*{6}[A-Za-z0-9_-]{4})$/.test(value) ? value : '••••••••'
}

export const botUsernamePattern = /^[A-Za-z][A-Za-z0-9_]{4,31}$/

export function validAdminChat(value: string): boolean {
  return value.startsWith('@') ? botUsernamePattern.test(value.slice(1))
    : /^-?[1-9]\d{0,15}$/.test(value) && Math.abs(Number(value)) < 2 ** 52
}

export function telegramBotUrl(username: string): string {
  const name = username.trim()
  return botUsernamePattern.test(name) ? `https://t.me/${name}` : ''
}

/** 测试消息用已保存（baseline）设置判定，不看未保存的表单修改。 */
export function canTestTelegram(baseline: SettingsForm, savedBotTokenMask: string): boolean {
  return baseline.tg_enabled && !!savedBotTokenMask && validAdminChat(baseline.tg_chat_id.trim())
}

export const providerOptions = [
  { label: 'cf_admin_api（推荐）', value: 'cf_admin_api' },
  { label: 'static_pool（预置邮箱池）', value: 'static_pool' }]

export const payMethodOptions = [
  { label: '2 · 支付宝（allinpay）', value: '2' },
  { label: '9 · 香港支付宝（mbpay）', value: '9' },
  { label: '22 · OnlyPay 收银台', value: '22' }]

function str(data: Record<string, unknown>, key: string, fallback: string): string {
  const v = data[key]
  if (typeof v === 'string') return v
  if (typeof v === 'number') return String(v)
  return fallback
}

function num(data: Record<string, unknown>, key: string, fallback: number): number {
  const v = data[key]
  if (typeof v === 'number' && Number.isFinite(v)) return v
  if (typeof v === 'string' && v.trim() !== '' && Number.isFinite(Number(v))) return Number(v)
  return fallback
}

function bool(data: Record<string, unknown>, key: string, fallback: boolean): boolean {
  const v = data[key]
  if (typeof v === 'boolean') return v
  if (typeof v === 'number') return v !== 0
  if (typeof v === 'string') return v === 'true' || v === '1'
  return fallback
}

export interface ParsedSettings { form: SettingsForm; savedBotTokenMask: string; secretsSet: SecretsSet }

/** 服务端设置 → 表单模型；密钥字段不回填，只记录是否已设置与 Token 脱敏值。 */
export function parseSettings(data: Record<string, unknown>): ParsedSettings {
  const next = emptySettings()
  next.tg_enabled = bool(data, 'tg_enabled', false)
  const savedBotTokenMask = tokenMask(data.tg_bot_token)
  next.tg_bot_username = str(data, 'tg_bot_username', ''); next.tg_chat_id = str(data, 'tg_chat_id', '')
  next.tg_daily_report = bool(data, 'tg_daily_report', false)
  next.tg_sms_number_ids = savedNumberIds(data.tg_sms_number_ids)
  next.nodeloc_oauth_enabled = bool(data, 'nodeloc_oauth_enabled', false)
  next.nodeloc_oauth_issuer = str(data, 'nodeloc_oauth_issuer', 'https://www.nodeloc.com')
  next.nodeloc_oauth_client_id = str(data, 'nodeloc_oauth_client_id', '')
  const oauthSecretSet = str(data, 'nodeloc_oauth_client_secret', '') !== ''
  next.nodeloc_oauth_scopes = str(data, 'nodeloc_oauth_scopes', 'openid profile email')
  next.nodeloc_oauth_redirect_uri = str(data, 'nodeloc_oauth_redirect_uri', '')
  next.site_register_daily_limit = num(data, 'site_register_daily_limit', 0)
  next.site_register_hourly_limit = num(data, 'site_register_hourly_limit', 0)
  next.mail_provider = str(data, 'mail_provider', 'cf_admin_api')
  next.mail_base = str(data, 'mail_base', '')
  const mailPasswordSet = str(data, 'mail_admin_password', '') !== ''
  next.mail_domain = str(data, 'mail_domain', '')
  next.sms_poll_min = num(data, 'sms_poll_min', 25); next.sms_poll_max = num(data, 'sms_poll_max', 45)
  next.public_refresh_interval = num(data, 'public_refresh_interval', 40)
  next.cf_turnstile_enabled = bool(data, 'cf_turnstile_enabled', false)
  next.cf_turnstile_site_key = str(data, 'cf_turnstile_site_key', '')
  const turnstileSecretSet = str(data, 'cf_turnstile_secret', '') !== ''
  next.cf_turnstile_secret = ''
  next.public_base_url = str(data, 'public_base_url', '')
  next.order_poll_interval = num(data, 'order_poll_interval', 10)
  next.public_rate_limit = num(data, 'public_rate_limit', 6)
  next.keepalive_enabled = bool(data, 'keepalive_enabled', true)
  next.keepalive_window_start = str(data, 'keepalive_window_start', '02:00')
  next.keepalive_window_end = str(data, 'keepalive_window_end', '06:00')
  next.kitesim_trial_package_id = str(data, 'kitesim_trial_package_id', '')
  next.kitesim_fallback_package_id = str(data, 'kitesim_fallback_package_id', '')
  next.kitesim_pay_method_id = String(num(data, 'kitesim_pay_method_id', 2))
  next.kitesim_min_interval_ms = num(data, 'kitesim_min_interval_ms', 300)
  next.kitesim_max_concurrency = num(data, 'kitesim_max_concurrency', 2)
  next.mcp_enabled = bool(data, 'mcp_enabled', true)
  next.mcp_refresh_limit = num(data, 'mcp_refresh_limit', 6); next.mcp_refresh_interval = num(data, 'mcp_refresh_interval', 10)
  next.site_api_key_limit = num(data, 'site_api_key_limit', 10)
  next.renewal_reminder_enabled = bool(data, 'renewal_reminder_enabled', true)

  return { form: next, savedBotTokenMask, secretsSet: {
    mail_admin_password: mailPasswordSet,
    nodeloc_oauth_client_secret: oauthSecretSet,
    cf_turnstile_secret: turnstileSecretSet } }
}

// 表单 → 保存 payload：字段顺序与原实现一致（dirty 快照按 JSON 比较）；
// 密钥留空或含星号时省略该字段，表示保留服务端原值。
export function buildValues(f: SettingsForm): Record<string, unknown> {
  const v: Record<string, unknown> = {
    tg_enabled: f.tg_enabled,
    tg_bot_username: f.tg_bot_username.trim(),
    tg_chat_id: f.tg_chat_id.trim(),
    tg_daily_report: f.tg_daily_report,
    tg_sms_number_ids: parseSmsNumberIds(f.tg_sms_number_ids),
    nodeloc_oauth_enabled: f.nodeloc_oauth_enabled,
    nodeloc_oauth_issuer: f.nodeloc_oauth_issuer.trim(),
    nodeloc_oauth_client_id: f.nodeloc_oauth_client_id.trim(),
    nodeloc_oauth_scopes: f.nodeloc_oauth_scopes.trim(),
    nodeloc_oauth_redirect_uri: f.nodeloc_oauth_redirect_uri.trim(),
    site_register_daily_limit: Math.max(0, Math.min(100000, Number(f.site_register_daily_limit) || 0)),
    site_register_hourly_limit: Math.max(0, Math.min(100000, Number(f.site_register_hourly_limit) || 0)),
    mail_provider: f.mail_provider,
    mail_base: f.mail_base,
    mail_domain: f.mail_domain,
    sms_poll_min: f.sms_poll_min,
    sms_poll_max: f.sms_poll_max,
    public_refresh_interval: Math.max(30, Number(f.public_refresh_interval) || 40),
    cf_turnstile_enabled: f.cf_turnstile_enabled,
    cf_turnstile_site_key: f.cf_turnstile_site_key.trim(),
    ...(f.cf_turnstile_secret.trim() ? { cf_turnstile_secret: f.cf_turnstile_secret.trim() } : {}),
    public_base_url: f.public_base_url.trim(),
    order_poll_interval: f.order_poll_interval,
    public_rate_limit: f.public_rate_limit,
    keepalive_enabled: f.keepalive_enabled,
    keepalive_window_start: f.keepalive_window_start,
    keepalive_window_end: f.keepalive_window_end,
    kitesim_trial_package_id: f.kitesim_trial_package_id,
    kitesim_fallback_package_id: f.kitesim_fallback_package_id,
    kitesim_pay_method_id: Number(f.kitesim_pay_method_id) || 2,
    kitesim_min_interval_ms: f.kitesim_min_interval_ms,
    kitesim_max_concurrency: f.kitesim_max_concurrency,
    mcp_enabled: f.mcp_enabled,
    mcp_refresh_limit: Math.max(1, Math.min(60, Number(f.mcp_refresh_limit) || 6)),
    mcp_refresh_interval: Math.max(3, Math.min(120, Number(f.mcp_refresh_interval) || 10)),
    site_api_key_limit: Math.max(1, Math.min(50, Number(f.site_api_key_limit) || 10)),
    renewal_reminder_enabled: f.renewal_reminder_enabled,
  }
  const token = f.tg_bot_token.trim()
  if (token && !token.includes('*')) v.tg_bot_token = token
  const mailPwd = f.mail_admin_password.trim()
  if (mailPwd && !mailPwd.includes('*')) v.mail_admin_password = mailPwd
  const oauthSecret = f.nodeloc_oauth_client_secret.trim()
  if (oauthSecret && !oauthSecret.includes('*')) v.nodeloc_oauth_client_secret = oauthSecret
  return v
}

/** 含星号的密钥无法区分是脱敏回填还是真值，保存前必须拦截（dirty 判定也用它）。 */
export function hasUnusableSecret(f: SettingsForm): boolean {
  return [f.tg_bot_token, f.mail_admin_password, f.nodeloc_oauth_client_secret]
    .some((value) => value.includes('*'))
}

/** 保存前校验，返回首个错误文案（空串表示通过）；检查顺序与原实现一致。 */
export function validateSettingsForm(f: SettingsForm, secretsSet: SecretsSet): string {
  if (hasUnusableSecret(f)) return '凭据不能包含星号。若不需修改，请留空。'
  const name = f.tg_bot_username.trim()
  const chat = f.tg_chat_id.trim()
  const ids = parseSmsNumberIds(f.tg_sms_number_ids)
  const oauthIssuer = f.nodeloc_oauth_issuer.trim()
  const oauthClientId = f.nodeloc_oauth_client_id.trim()
  const oauthSecret = f.nodeloc_oauth_client_secret.trim()
  const oauthRedirect = f.nodeloc_oauth_redirect_uri.trim()
  const oauthScopes = f.nodeloc_oauth_scopes.trim().split(/\s+/).filter(Boolean)
  const oauthEnabled = f.nodeloc_oauth_enabled
  if (f.sms_poll_max < f.sms_poll_min) return '私有号码最长间隔不能小于最短间隔。'
  if (f.cf_turnstile_enabled && (!f.cf_turnstile_site_key.trim()
      || (!f.cf_turnstile_secret.trim() && !secretsSet.cf_turnstile_secret))) {
    return '启用 Turnstile 人机验证前请填写 Site Key 和 Secret Key。'
  }
  const publicBase = f.public_base_url.trim()
  if (publicBase && !/^https?:\/\/[^/]+$/i.test(publicBase)) {
    return '站点公开地址应为 http(s)://域名[:端口]，不要带路径。'
  }
  try {
    if (oauthIssuer && (new URL(oauthIssuer).protocol !== 'https:' || new URL(oauthIssuer).pathname !== '/')) throw new Error('issuer')
    if (oauthRedirect && !/^https?:\/\//.test(oauthRedirect)) throw new Error('redirect')
  } catch {
    return 'NodeLoc Issuer 必须是 HTTPS 站点根地址，回调地址必须是完整的 HTTP(S) 地址。'
  }
  // 未启用 NodeLoc 登录时允许这些字段为空，否则关闭状态下的其它设置无法保存。
  if (oauthEnabled || oauthScopes.length) {
    if (!oauthScopes.includes('openid') || oauthScopes.some(scope => !['openid', 'profile', 'email', 'nodeloc.tier'].includes(scope))) {
      return 'NodeLoc Scopes 必须包含 openid，且只能使用 openid、profile、email、nodeloc.tier。'
    }
  }
  if (oauthEnabled && (!oauthIssuer || !oauthClientId || (!oauthSecret && !secretsSet.nodeloc_oauth_client_secret))) {
    return '启用 NodeLoc 登录前请填写 Issuer、Client ID 和 Client Secret。'
  }
  if (name && !botUsernamePattern.test(name)) {
    return '机器人用户名须以英文字母开头，共 5–32 位，只包含字母、数字和下划线，不加 @。'
  }
  if (chat && !validAdminChat(chat)) return '管理员接收 Chat ID 应为数字会话 ID 或以 @ 开头的频道名。'
  if (ids === null) return '请更正「推送给管理员的私有号码 #ID」。'
  return ''
}

/** 保存成功后回填表单：清密钥输入、trim 用户名/Chat ID、规范化 #ID 文本。 */
export function clearedAfterSave(f: SettingsForm): SettingsForm {
  return { ...f, tg_bot_token: '', tg_bot_username: f.tg_bot_username.trim(),
    tg_chat_id: f.tg_chat_id.trim(),
    tg_sms_number_ids: savedNumberIds(parseSmsNumberIds(f.tg_sms_number_ids)),
    mail_admin_password: '', nodeloc_oauth_client_secret: '' }
}

/** 服务端回调是 http 且非本机时提示（NodeLoc 通常要求 https）。 */
export function isCallbackInsecure(serverCallback: string): boolean {
  return /^http:\/\//i.test(serverCallback)
    && !/^http:\/\/(localhost|127\.0\.0\.1|\[::1\])/i.test(serverCallback)
}

/** 表单推导的 OAuth 回调展示值；origin 缺省时只给路径。 */
export function oauthCallbackUrl(f: SettingsForm, origin?: string): string {
  const base = f.public_base_url.trim()
  if (base) return `${base.replace(/\/$/, '')}/api/site/oauth/nodeloc/callback`
  if (f.nodeloc_oauth_redirect_uri) return f.nodeloc_oauth_redirect_uri
  return origin ? `${origin}/api/site/oauth/nodeloc/callback` : '/api/site/oauth/nodeloc/callback'
}

/** 保存失败文案里若回显了刚输入的 Token，打码后再展示。 */
export function redactSecret(reason: string, secret: string): string {
  return secret ? reason.split(secret).join('••••••••') : reason
}

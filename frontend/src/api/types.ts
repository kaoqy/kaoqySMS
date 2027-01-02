/** 与后端契约一一对应的类型定义（字段名不可更改） */

export interface Paged<T> {
  items: T[]
  total: number
  page: number
  size: number
}

/** 上游插件（v0.3.0，契约见 docs/PROVIDERS.md API 章节） */
export type ProviderMode = 'auto' | 'manual'
export type ProxyMode = 'none' | 'specified' | 'random'
export type ProviderFieldType = 'text' | 'password' | 'email' | 'select' | 'textarea'

export interface ProviderCountry {
  code: string
  name: string
  assignment: NumberAssignment | string
}

export interface ProviderFieldOption {
  value: string
  label: string
}

/** 添加账号表单字段声明：前端按 modes 过滤、按 type 渲染、按 required_modes 校验。 */
export interface ProviderAccountField {
  name: string
  label: string
  type: ProviderFieldType | string
  required: boolean
  modes: ProviderMode[] | string[]
  required_modes: ProviderMode[] | string[]
  placeholder: string
  help: string
  secret: boolean
  options: ProviderFieldOption[]
}

export interface Provider {
  id: string
  name: string
  description: string
  version: string
  countries: ProviderCountry[]
  capabilities: string[]
  modes: ProviderMode[] | string[]
  account_fields: ProviderAccountField[]
  enabled: boolean
  accounts_count: number
  numbers_count: number
  orders_count: number
  cooldown_remaining?: number
}

export interface ProviderList {
  items: Provider[]
  total: number
}

/** POST /admin/accounts/add 响应（manual 时 account/login 有值，auto 时 task_id 有值）。 */
export interface AddAccountResult {
  mode: ProviderMode
  provider: string
  account_ids: number[]
  task_id: string | null
  account: Account | null
  login: LoginOutcome | null
  proxy_ids: (number | null)[]
}

export interface SetupStatus {
  needs_setup: boolean
  version: string
  app_name: string
}

export interface PublicNumber {
  slug: string
  country_code: string
  provider?: string
  /** 支持发信的 provider 才为 true；发送必须登录（后端拦截）。 */
  can_send?: boolean
  phone_number: string
  phone_display: string
  label: string | null
  sms_count: number
  last_sms_at: string | null
  expire_at: string | null
  days_left: number | null
  remaining_seconds?: number | null
  expired?: boolean
  expiring_soon?: boolean
}

export interface PublicSms {
  id: number
  sender: string | null
  content: string
  code: string | null
  send_time: string | null
  /** 管理员短信列表带方向（outbound 为平台发送）；公开页恒 inbound/缺失。 */
  direction?: 'inbound' | 'outbound' | string
  receiver?: string | null
}

/** Dial 每账号发短信配额（50 条/账号）；非 Dial 号码为 null/缺失。 */
export interface SmsSendQuota {
  used: number
  limit: number
  remaining: number
}

/** POST /admin/accounts/dial/register/* guided 注册响应。 */
export interface DialGuidedResult {
  account: Account
  account_id: number
  provider: string
  register_state: RegisterState | string
  next_step: 'coupon' | 'verify_email' | 'register_number' | 'verify_number' | 'done' | string | null
  message: string | null
  sync: { imported?: number; updated?: number; total?: number; balance?: number | null; expire_at?: string | null } | null
  sync_error: string | null
}

/** 发信箱一行（outbound）。 */
export interface OutboxItem {
  id: number
  number_id: number
  phone_number: string | null
  phone_display: string | null
  provider: string | null
  receiver: string | null
  content: string
  status: string
  sender_username: string | null
  fetched_at: string | null
}

/** 发短信响应（管理员/公开号/私有号三入口同构）。 */
export interface SendSmsResult {
  id: number
  remote_id: string | null
  status: string
  to: string
  from: string
  sms_send_quota: SmsSendQuota
}

export interface PublicNumbersResponse {
  items: PublicNumber[]
  updated_at: string
  next_refresh_after?: number
}

export interface PublicSmsResponse {
  number: Pick<PublicNumber, 'slug' | 'phone_display'> & Partial<Pick<PublicNumber, 'expire_at' | 'days_left' | 'remaining_seconds' | 'expired' | 'expiring_soon'>>
  items: PublicSms[]
  total: number
  cached: boolean
  refreshing?: boolean
  fetched_at: string
  next_refresh_after: number
}

export type AccountStatus = 'active' | 'need_relogin' | 'banned' | 'disabled'

export type RegisterState =
  | 'none'
  | 'fetching_mail'
  | 'mail_created'
  | 'code_sent'
  | 'code_received'
  | 'signed_up'
  | 'logged_in'
  | 'failed'
  | 'dial_pending_coupon'
  | 'dial_awaiting_email_code'
  | 'dial_awaiting_phone'
  | 'dial_awaiting_sms_code'

export interface Account {
  id: number
  /** 所属上游插件 id（旧后端可能缺失，前端按 kitesim 兜底展示）。 */
  provider?: string
  upstream_user_id?: number | null
  numbers_count?: number
  proxy_name?: string | null
  email: string
  kitesim_user_id: number | null
  proxy_id: number | null
  status: AccountStatus | string
  register_state: RegisterState | string
  balance: number | null
  note: string | null
  last_error: string | null
  last_login_at: string | null
  next_keepalive_at: string | null
  token_updated_at: string | null
  has_token: boolean
  has_password: boolean
  created_at: string | null
}

export interface AccountPassword {
  email: string
  password: string
}

export interface LoginOutcome {
  ok: boolean
  message: string
}

export interface AccountNumberRef {
  id: number
  provider?: string
  phone_display: string
  status: string
  is_public: boolean
  expire_at: string | null
}

export interface AccountDetail extends Account {
  numbers: AccountNumberRef[]
}

export interface Pkg {
  id: string
  /** null 表示价格未知，展示「价格以支付页为准」，不要显示 $0。 */
  buy_price: number | null
  duration_type: number | null
  duration_value: number | null
  label: string
  recommended: boolean
  /** 选号接口返回；续费接口不返回该字段，故为可选 */
  already_bought?: boolean
  /** Dial 套餐带真实到期（认领时长不得超过）；后端选号接口可能不透传，故可选 */
  expire_at?: string | null
}

/** GET /admin/numbers/{id}/renew-options */
export interface RenewOptions {
  provider?: string
  phone_number: string
  country_code: string
  packages: Pkg[]
}

/** POST /admin/accounts/{id}/sync-numbers */
export interface SyncResult {
  imported: number
  updated: number
  total: number
}

/** 分配方式：CA 挑具体号码；US/AU 随机分配，候选项不带具体号码。 */
export type NumberAssignment = 'selected' | 'random'

export interface Candidate {
  provider?: string
  /** CA 为具体号码；US/AU 随机分配时为空字符串，下单原样传空。 */
  phone_number: string
  /** CA 为展示号码；US/AU 随机分配时为「随机分配」。 */
  phone_display: string
  /** null 表示价格未知（随机项常见），展示「价格以支付页为准」，不要显示 $0。 */
  buy_price: number | null
  /** 号码所属国家（CA/US/AU）；下单 country 以此为准。 */
  country_code: string
  assignment?: NumberAssignment | string
  /** Dial 已同步号码的真实到期估算（后端可能不透传）。 */
  expire_at?: string | null
  /** 随机项可能为空数组：仍可下单，下单时 package_id 不传。 */
  packages: Pkg[]
}

/** 单个国家的拉取结果；partial 成功时失败国家 error 有值、count 为 0。 */
export interface AvailableCountry {
  country_code: string
  assignment?: NumberAssignment | string
  /** 本批返回的候选项数（随机国家至多 1 个）。 */
  count: number
  /** 上游可分配数量（随机国家）；缺失时前端不展示。 */
  available_count?: number | null
  error?: string | null
}

/** GET /admin/accounts/{id}/available-numbers?countries=CA,US,AU（旧 country=CA 兼容） */
export interface AvailableNumbers {
  provider?: string
  /** 无候选项时后端返回 null。 */
  batch_id: string | null
  fetched_at: string
  items: Candidate[]
  countries?: AvailableCountry[]
  /** 无候选项时的后端提示（如 Dial 需先同步号码）。 */
  hint?: string | null
}

export interface OrderCreated {
  provider?: string
  order_no: string
  order_id: number | null
  number_id: number
  /** 随机分配（US/AU）支付确认前可能为空，支付后才是实际号码。 */
  phone_number: string
  phone_display: string
  assignment?: NumberAssignment | string
  country_code?: string
  paid_amount: number
  /** 续费接口用 amount 表示订单金额（与 paid_amount 同义），故可选 */
  amount?: number
  currency: string
  channel_amount: number | null
  channel_currency: string | null
  pay_url: string
  expire_at: string | null
  status: string
}

export type OrderStatus = 'created' | 'pending' | 'paid' | 'expired' | 'cancelled' | 'failed'

export interface OrderRow {
  provider?: string
  id: number
  order_no: string
  order_id: number | null
  account_id: number
  number_id: number
  phone_number: string
  package_id: string
  amount: number
  currency: string
  channel_amount: number | null
  channel_currency: string | null
  pay_method_id: number
  pay_url: string | null
  out_trans_no: string | null
  out_trade_no: string | null
  status: OrderStatus | string
  upstream_result_code: string | null
  error_msg: string | null
  expire_at: string | null
  paid_at: string | null
  created_at: string | null
}

export interface OrderDetailNumber {
  provider?: string
  id: number
  phone_display: string
  status: string
  is_public: boolean
  public_slug: string | null
}

export interface OrderDetail extends OrderRow {
  number: OrderDetailNumber | null
}

export interface OrderCheckResult {
  provider?: string
  status: 'paid' | 'pending' | 'expired' | 'failed'
  order_no: string
  message?: string
  number?: OrderDetailNumber
}

export interface PayUrlResult {
  provider?: string
  order_no: string
  pay_url: string
  out_trans_no: string
}

export type NumberStatus = 'unpaid' | 'active' | 'expired' | 'released'

export interface AdminNumber {
  provider?: string
  id: number
  owner_user_id?: number | null
  account_id: number
  country_code: string
  phone_number: string
  phone_display: string
  label: string | null
  status: NumberStatus | string
  is_public: boolean
  public_slug: string
  order_no: string | null
  order_id: number | null
  sms_count: number
  poll_count?: number
  expire_at: string | null
  last_sms_at: string | null
  last_polled_at: string | null
  last_error: string | null
  /** 完整天数（向下取整）；过期为负数，未知为 null。 */
  days_left: number | null
  remaining_seconds?: number | null
  expired?: boolean
  renewable: boolean
  /** 仍有效且距离到期不超过七天。 */
  expiring_soon: boolean
  /** 用户使用期已超过上游真实服务期，需要管理员真实续费。 */
  renewal_pending?: boolean
  renewal_hint?: string | null
  upstream_hint?: string | null
  owner_username?: string | null
  /** 站点用户按月计费的使用期；前台只展示它，管理员两条时间轴都能看到。 */
  user_expire_at?: string | null
  user_days_left?: number | null
  user_remaining_seconds?: number | null
  user_expired?: boolean
  needs_upstream_renewal?: boolean
  upstream_expiring?: boolean
  service_state?: 'ok' | 'ended'
  entitlement_configured?: boolean
  /** Dial 发短信配额；非 Dial 为 null/缺失。 */
  sms_send_quota?: SmsSendQuota | null
  /** 支持发信的 provider（Dial）才为 true，kitesim 不显示发信入口。 */
  can_send?: boolean
  upstream_id?: string | null
}

export interface AdminSms extends PublicSms {
  receiver: string | null
  fetched_at: string | null
}

export interface AdminNumberDetail extends AdminNumber {
  owner: { id: number; username: string; email: string | null; status: string } | null
  order: {
    order_no: string
    provider?: string
    status: string
    channel_amount: number | null
    channel_currency: string | null
    paid_at: string | null
  } | null
  sms_preview: PublicSms[]
}

export interface AdminSmsResponse {
  number: AdminNumber
  items: AdminSms[]
  fetched_at: string
}

export interface Stats {
  public_polls: number
  site_users: number
  site_users_active: number
  api_keys: number
  renewals_needed: number
  accounts: number
  accounts_active: number
  numbers: number
  numbers_active: number
  numbers_public: number
  sms: number
  orders: number
  orders_paid: number
  pay_success_rate: number
  accounts_need_relogin?: number
  accounts_banned?: number
  accounts_disabled?: number
  accounts_with_numbers?: number
  accounts_empty?: number
  numbers_private?: number
  numbers_expiring_7d?: number
  polls_today?: number
  sms_today?: number
  site_users_today?: number
  redemptions_today?: number
  turnstile_enabled?: boolean
  /** 近 14 个上海自然日序列（仪表盘趋势图）；旧后端可能不返回。 */
  trend_14d?: {
    days: string[]
    sms: number[]
    orders_paid: number[]
    site_users: number[]
    redemptions: number[]
  }
}

export interface JobRow {
  id: string
  next_run: string | null
}

export interface AuditLog {
  id: number
  actor: string
  action: string
  target_type: string | null
  target_id: string | null
  payload: unknown
  ip: string | null
  created_at: string | null
}

export interface SiteUserRow {
  id: number
  username: string
  email: string | null
  status: 'active' | 'disabled' | string
  password_set: boolean
  oauth: boolean
  avatar_url: string | null
  created_at: string | null
  last_login_at: string | null
  numbers_count: number
  redemptions_count: number
  sms_count: number
  api_keys_count?: number
}

export interface SiteUserNumber {
  id: number
  phone_number: string
  phone_display: string
  country_code: string
  label: string | null
  status: string
  user_expire_at: string | null
  user_days_left: number | null
  user_expired: boolean
  service_state: 'ok' | 'ended'
  needs_upstream_renewal: boolean
  upstream_expire_at: string | null
  sms_count: number
}

export interface SiteUserKey {
  id: number
  name: string
  prefix: string
  all_numbers: boolean
  created_at: string | null
  last_used_at: string | null
}

export interface SiteUserDetail extends SiteUserRow {
  numbers: SiteUserNumber[]
  api_keys: SiteUserKey[]
  needs_upstream_renewal: number
}

export interface AdminApiKey {
  id: number
  user_id: number
  username: string | null
  name: string
  prefix: string
  all_numbers: boolean
  number_ids: number[] | null
  numbers: { id: number; phone_display: string; country_code: string; label: string | null }[]
  state: 'active' | 'revoked' | 'expired'
  request_count: number
  created_at: string | null
  last_used_at: string | null
  expires_at: string | null
  revoked_at: string | null
}


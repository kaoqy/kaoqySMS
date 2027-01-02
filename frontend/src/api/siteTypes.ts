import type { Paged, PublicSms, SmsSendQuota } from './types'

export interface TurnstileStatus {
  enabled: boolean
  site_key: string
}

export interface SiteOAuthStatus {
  enabled: boolean
  provider: string
  email_scope: boolean
}

export interface SiteMe {
  username: string
  email: string | null
  avatar_url: string | null
  password_set: boolean
  oauth: boolean
  /** 持有支持发信 provider 的号码 / 已有发信记录（发信箱入口可见性）。 */
  has_sendable_number?: boolean
  has_outbox?: boolean
  last_login_at: string | null
}

/** Site browse rows expose only an opaque slug and a masked number. */
export interface AvailableSiteNumber {
  id: string
  phone_masked: string
  country_code: string
  package_id: string | null
  label: null
}

export interface AvailableSiteNumbers extends Paged<AvailableSiteNumber> {
  countries: string[]
}

export interface SiteRedeemResult {
  number_id: number
  phone_display: string
  /** 站点使用期，不是 KiteSim 的真实到期时间。 */
  expire_at: string | null
  entitlement_days: number
  sms_count: number
  order_no: string
  already_redeemed?: boolean
  already_renewed?: boolean
}

/** These rows and their SMS snapshots are returned only to their site owner. */
export interface SiteNumber {
  id: number
  provider?: string
  can_send?: boolean
  sms_send_quota?: SmsSendQuota | null
  phone_number: string
  phone_display: string
  country_code: string
  label: string | null
  status: string
  expire_at: string | null
  sms_count: number
  days_left: number | null
  remaining_seconds: number | null
  expired: boolean
  expiring_soon: boolean
  service_state: 'ok' | 'ended'
  entitlement_active: boolean
  renewable: boolean
}

export interface SiteSmsSnapshot {
  number: SiteNumber
  items: PublicSms[]
  total: number
  fetched_at: string
  refreshed?: boolean
  added?: number
  next_refresh_after: number
}

export interface SiteRedemption {
  id: number
  order_no: string
  kind: 'redeem' | 'renew'
  days: number | null
  code_masked: string | null
  phone_masked: string | null
  created_at: string | null
  expire_at: string | null
  number_id: number | null
}

export interface SiteOrder extends SiteRedemption {
  username: string
}

export interface SiteTelegram {
  bot_ready: boolean
  bot_username: string | null
  tg_chat_id: string | null
  verified: boolean
}

export interface SiteTelegramBindResult {
  /** The binding code is delivered in Telegram; this response contains only its lifetime. */
  expires_in: number
}

export type RedeemCodeStatus = 'active' | 'disabled' | 'expired' | 'exhausted'

export interface RedeemCodeRow {
  id: number
  code_masked: string
  package_id: string | null
  duration_days: number
  max_uses: number
  used_count: number
  disabled: boolean
  status: RedeemCodeStatus
  expires_at: string | null
  note: string | null
  created_at: string | null
  created_by: string | number | null
}

export interface CreateRedeemCodes {
  count: number
  package_id?: string
  duration_days?: number
  max_uses?: number
  expires_at?: string
  note?: string
}

export interface UpdateRedeemCode {
  disabled?: boolean
  max_uses?: number
  expires_at?: string | null
}


export interface ApiKeyNumber {
  id: number
  phone_display: string
  country_code: string
  label: string | null
}

export interface SiteApiKey {
  id: number
  name: string
  prefix: string
  all_numbers: boolean
  number_ids: number[] | null
  numbers: ApiKeyNumber[]
  state: 'active' | 'revoked' | 'expired'
  request_count: number
  created_at: string | null
  last_used_at: string | null
  expires_at: string | null
  revoked_at: string | null
}

export interface SiteApiKeyCreated extends SiteApiKey {
  /** 明文只在创建时返回一次。 */
  key: string
}

export interface SiteApiKeysData {
  items: SiteApiKey[]
  numbers: ApiKeyNumber[]
  endpoint: string
  key_limit: number
  mcp_enabled: boolean
  refresh_limit_per_minute: number
  refresh_interval_seconds: number
}

import type { Paged, PublicSms } from './types'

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
  last_login_at: string | null
}

/** Site browse rows expose only an opaque slug and a masked number. */
export interface AvailableSiteNumber {
  id: string
  phone_masked: string
  country_code: string
  package_id: string | null
  label: null
  expire_at: string | null
}

export interface AvailableSiteNumbers extends Paged<AvailableSiteNumber> {
  countries: string[]
}

export interface SiteRedeemResult {
  number_id: number
  phone_display: string
  expire_at: string | null
  sms_count: number
  order_no: string
  already_redeemed?: boolean
}

/** These rows and their SMS snapshots are returned only to their site owner. */
export interface SiteNumber {
  id: number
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
}

export interface SiteSmsSnapshot {
  number: SiteNumber
  items: PublicSms[]
  total: number
  fetched_at: string
  next_refresh_after: number
}

export interface SiteRedemption {
  id: number
  order_no: string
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

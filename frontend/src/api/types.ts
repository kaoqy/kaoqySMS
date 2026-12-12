export interface PublicNumber {
  slug: string
  country_code: string
  phone_number: string
  phone_display: string
  label: string | null
  sms_count: number
  last_sms_at: string | null
  expire_at: string | null
  days_left: number | null
}

export interface PublicSms {
  id: number
  sender: string | null
  content: string
  code: string | null
  send_time: string | null
}

export interface Account {
  id: number
  email: string
  kitesim_user_id: number | null
  status: string
  register_state: string
  balance: number | null
  note: string | null
  last_error: string | null
  last_login_at: string | null
  next_keepalive_at: string | null
  has_token: boolean
}

export interface Pkg {
  id: string
  buy_price: number
  duration_type: number | null
  duration_value: number | null
  label: string
  recommended: boolean
  already_bought: boolean
}

export interface Candidate {
  phone_number: string
  phone_display: string
  buy_price: number
  packages: Pkg[]
}

export interface OrderInfo {
  order_no: string
  order_id: number | null
  number_id?: number
  phone_display: string
  paid_amount: number
  currency: string
  channel_amount: number | null
  channel_currency: string | null
  pay_url: string
  expire_at: string | null
  status: string
}

export interface AdminNumber {
  id: number
  account_id: number
  country_code: string
  phone_number: string
  phone_display: string
  label: string | null
  status: string
  is_public: boolean
  public_slug: string
  order_no: string | null
  order_id: number | null
  sms_count: number
  expire_at: string | null
  last_sms_at: string | null
  last_error: string | null
}

export interface AdminSms extends PublicSms {
  receiver: string | null
  fetched_at: string | null
}

export interface Paged<T> { items: T[]; total: number; page: number; size: number }

export interface Stats {
  accounts: number
  accounts_active: number
  numbers: number
  numbers_active: number
  numbers_public: number
  sms: number
  orders: number
  orders_paid: number
  pay_success_rate: number
}

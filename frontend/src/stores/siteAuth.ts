import { defineStore } from 'pinia'
import { apiGet, apiPost, ApiError } from '@/api/client'
import type { SiteMe } from '@/api/siteTypes'

const SITE_KEY = 'kaoqysms_site_authed'
export function markSiteAuthed(value: boolean): void {
  try {
    if (value) localStorage.setItem(SITE_KEY, '1')
    else localStorage.removeItem(SITE_KEY)
  } catch { /* The server cookie is the authority. */ }
}

let pending: Promise<boolean> | null = null
let authEpoch = 0

export const useSiteAuthStore = defineStore('siteAuth', {
  state: () => ({
    username: '',
    email: '',
    avatarUrl: '',
    passwordSet: true,
    oauth: false,
    hasSendableNumber: false,
    hasOutbox: false,
    checked: false,
  }),
  getters: {
    needsPassword: (state) => !!state.username && !state.passwordSet,
  },
  actions: {
    async register(username: string, password: string, email?: string, turnstileToken?: string) {
      await apiPost('/site/register', {
        username, password, email: email || undefined,
        turnstile_token: turnstileToken || undefined,
      })
    },
    async login(username: string, password: string, turnstileToken?: string) {
      const data = await apiPost<{ username: string }>('/site/login', {
        username, password, turnstile_token: turnstileToken || undefined,
      })
      authEpoch++
      this.username = data.username
      this.passwordSet = true
      this.checked = true
      markSiteAuthed(true)
    },
    async me(force = true): Promise<boolean> {
      if (pending) return pending
      if (this.checked && !force) return !!this.username
      const epoch = authEpoch
      pending = apiGet<SiteMe>('/site/me').then((data) => {
        if (authEpoch === epoch) {
          this.username = data.username
          this.email = data.email ?? ''
          this.avatarUrl = data.avatar_url ?? ''
          this.passwordSet = data.password_set
          this.oauth = data.oauth
          this.hasSendableNumber = !!data.has_sendable_number
          this.hasOutbox = !!data.has_outbox
          this.checked = true
          markSiteAuthed(true)
        }
        return !!this.username
      }).catch((err: unknown) => {
        if (authEpoch === epoch && err instanceof ApiError && err.status === 401) {
          this.username = ''
          this.email = ''
          this.avatarUrl = ''
          this.passwordSet = true
          this.oauth = false
          this.hasSendableNumber = false
          this.hasOutbox = false
          this.checked = true
          markSiteAuthed(false)
        }
        return !!this.username
      }).finally(() => { pending = null })
      return pending
    },
    async logout() {
      await apiPost('/site/logout')
      authEpoch++
      this.username = ''
      this.email = ''
      this.avatarUrl = ''
      this.passwordSet = true
      this.oauth = false
      this.hasSendableNumber = false
      this.hasOutbox = false
      this.checked = true
      markSiteAuthed(false)
    },
  },
})

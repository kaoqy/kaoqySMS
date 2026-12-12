import { defineStore } from 'pinia'
import { apiGet, apiPost, ApiError } from '@/api/client'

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
  state: () => ({ username: '', checked: false }),
  actions: {
    async register(username: string, password: string, email?: string) {
      await apiPost('/site/register', { username, password, email: email || undefined })
    },
    async login(username: string, password: string) {
      const data = await apiPost<{ username: string }>('/site/login', { username, password })
      authEpoch++
      this.username = data.username
      this.checked = true
      markSiteAuthed(true)
    },
    async me(force = true): Promise<boolean> {
      if (pending) return pending
      if (this.checked && !force) return !!this.username
      const epoch = authEpoch
      pending = apiGet<{ username: string }>('/site/me').then((data) => {
        if (authEpoch === epoch) {
          this.username = data.username
          this.checked = true
          markSiteAuthed(true)
        }
        return !!this.username
      }).catch((err: unknown) => {
        if (authEpoch === epoch && err instanceof ApiError && err.status === 401) {
          this.username = ''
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
      this.checked = true
      markSiteAuthed(false)
    },
  },
})

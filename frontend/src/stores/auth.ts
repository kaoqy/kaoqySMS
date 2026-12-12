import { defineStore } from 'pinia'
import { apiGet, apiPost } from '@/api/client'
import { markAuthed } from '@/router'

export const useAuthStore = defineStore('auth', {
  state: () => ({ username: '', checked: false }),
  actions: {
    async login(username: string, password: string) {
      const data = await apiPost<{ username: string }>('/admin/login', { username, password })
      this.username = data.username
      markAuthed(true)
    },
    async me() {
      try {
        const data = await apiGet<{ username: string }>('/admin/me')
        this.username = data.username
        markAuthed(true)
      } catch {
        this.username = ''
        markAuthed(false)
      } finally {
        this.checked = true
      }
    },
    async logout() {
      try { await apiPost('/admin/logout') } catch { /* ignore */ }
      this.username = ''
      markAuthed(false)
    },
  },
})

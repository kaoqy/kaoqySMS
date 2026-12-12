import { createRouter, createWebHistory } from 'vue-router'
import { apiGet } from '@/api/client'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/',
      component: () => import('@/layouts/PublicLayout.vue'),
      children: [
        { path: '', name: 'home', component: () => import('@/views/public/Home.vue') },
        {
          path: 'n/:slug',
          name: 'number',
          component: () => import('@/views/public/NumberDetail.vue'),
        },
      ],
    },
    {
      path: '/setup',
      name: 'setup',
      component: () => import('@/views/Setup.vue'),
    },
    {
      path: '/admin/login',
      name: 'login',
      component: () => import('@/views/admin/Login.vue'),
    },
    {
      path: '/admin',
      component: () => import('@/layouts/AdminLayout.vue'),
      meta: { admin: true },
      children: [
        { path: '', name: 'dashboard', component: () => import('@/views/admin/Dashboard.vue') },
        { path: 'accounts', name: 'accounts', component: () => import('@/views/admin/Accounts.vue') },
        { path: 'orders/new', name: 'orderNew', component: () => import('@/views/admin/OrderNew.vue') },
        { path: 'orders', name: 'orders', component: () => import('@/views/admin/Orders.vue') },
        { path: 'numbers', name: 'numbers', component: () => import('@/views/admin/Numbers.vue') },
        {
          path: 'numbers/:id',
          name: 'numberDetail',
          component: () => import('@/views/admin/NumberDetail.vue'),
        },
        { path: 'settings', name: 'settings', component: () => import('@/views/admin/Settings.vue') },
        { path: 'logs', name: 'logs', component: () => import('@/views/admin/Logs.vue') },
      ],
    },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

const AUTH_KEY = 'kaoqysms_authed'

let setupChecked = false
let needsSetup = false

export function resetSetupCache(): void {
  setupChecked = false
}

async function ensureSetupState(): Promise<void> {
  if (setupChecked) return
  try {
    const data = await apiGet<{ needs_setup: boolean }>('/public/setup-status')
    needsSetup = data.needs_setup
  } catch {
    needsSetup = false
  }
  setupChecked = true
}

router.beforeEach(async (to) => {
  await ensureSetupState()
  // 还没初始化：一律拉去向导
  if (needsSetup && to.name !== 'setup') return { name: 'setup' }
  // 已初始化：不再允许进向导
  if (!needsSetup && to.name === 'setup') return { name: 'login' }
  if (to.meta.admin && localStorage.getItem(AUTH_KEY) !== '1') {
    return { name: 'login', query: { next: to.fullPath } }
  }
  return true
})

export function markAuthed(v: boolean): void {
  if (v) localStorage.setItem(AUTH_KEY, '1')
  else localStorage.removeItem(AUTH_KEY)
}

export default router

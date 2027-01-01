import { createRouter, createWebHistory } from 'vue-router'
import { apiGet, setAdminUnauthorizedHandler } from '@/api/client'
import { useMessage } from '@/feedback'
import { useSiteAuthStore } from '@/stores/siteAuth'

const router = createRouter({
  history: createWebHistory(),
  scrollBehavior: (_to, _from, saved) => saved ?? { top: 0 },
  routes: [
    {
      path: '/',
      component: () => import('@/layouts/PublicLayout.vue'),
      children: [
        {
          path: '',
          name: 'home',
          component: () => import('@/views/public/Home.vue'),
          meta: { title: '公开号码目录' },
        },
        {
          path: 'n/:slug',
          name: 'number',
          component: () => import('@/views/public/NumberDetail.vue'),
          meta: { title: '号码详情' },
        },
        {
          // 兑换目录公开可浏览；只有确认兑换时才要求登录。
          path: 'shop', name: 'siteShop', component: () => import('@/views/site/Shop.vue'),
          meta: { title: '号码兑换' },
        },
        {
          path: 'me', name: 'siteMe', component: () => import('@/views/site/Me.vue'),
          meta: { title: '我的工作台', site: true },
        },
        {
          path: ':pathMatch(.*)*',
          name: 'notFound',
          component: () => import('@/views/NotFound.vue'),
          meta: { title: '页面未找到' },
        },
      ],
    },
    {
      path: '/setup',
      name: 'setup',
      component: () => import('@/views/Setup.vue'),
      meta: { title: '初始化向导' },
    },
    {
      path: '/login', name: 'siteLogin', component: () => import('@/views/site/SiteLogin.vue'),
      meta: { title: '站点登录', siteGuest: true },
    },
    {
      path: '/register', name: 'siteRegister', component: () => import('@/views/site/SiteRegister.vue'),
      meta: { title: '注册站点账号', siteGuest: true },
    },
    {
      path: '/set-password', name: 'siteSetPassword', component: () => import('@/views/site/SetPassword.vue'),
      meta: { title: '设置站点密码', sitePasswordSetup: true },
    },
    {
      path: '/admin/login',
      name: 'login',
      component: () => import('@/views/admin/Login.vue'),
      meta: { title: '管理员登录' },
    },
    {
      path: '/admin',
      component: () => import('@/layouts/AdminLayout.vue'),
      meta: { admin: true },
      children: [
        {
          path: '',
          name: 'dashboard',
          component: () => import('@/views/admin/Dashboard.vue'),
          meta: {
            title: '概览',
            subtitle: '账号池、号码与支付的整体运行状态',
          },
        },
        {
          path: 'accounts',
          name: 'accounts',
          component: () => import('@/views/admin/Accounts.vue'),
          meta: {
            title: '账号池',
            subtitle: '自动注册、手动添加与登录状态维护',
          },
        },
        {
          path: 'orders/new',
          name: 'orderNew',
          component: () => import('@/views/admin/OrderNew.vue'),
          meta: {
            title: '选号下单',
            subtitle: '挑选号码与套餐，生成支付宝支付链接',
          },
        },
        {
          path: 'orders',
          name: 'orders',
          component: () => import('@/views/admin/Orders.vue'),
          meta: {
            title: '订单',
            subtitle: '支付状态跟踪与链接管理',
          },
        },
        {
          path: 'redeem-codes', name: 'redeemCodes', component: () => import('@/views/admin/RedeemCodes.vue'),
          meta: { title: '兑换码', subtitle: '批量生成兑换码、限制套餐与管理可用次数' },
        },
        {
          path: 'site-orders', name: 'siteOrders', component: () => import('@/views/admin/SiteOrders.vue'),
          meta: { title: '用户兑换订单', subtitle: '追踪号码发放记录；与上游支付订单分开' },
        },
        {
          path: 'site-users', name: 'siteUsers', component: () => import('@/views/admin/SiteUsers.vue'),
          meta: { title: '站点用户', subtitle: '独立站点账号、持有号码与会话状态' },
        },
        {
          path: 'api-keys', name: 'apiKeys',
          component: () => import('@/views/admin/ApiKeys.vue'),
          meta: { title: 'API Key', subtitle: '站点用户的 MCP 凭据与号码范围' },
        },
        {
          path: 'proxies', name: 'proxies', component: () => import('@/views/admin/Proxies.vue'),
          meta: { title: 'SOCKS 代理', subtitle: '维护可信代理、测试连通并为上游账号指定出口' },
        },
        {
          path: 'numbers',
          name: 'numbers',
          component: () => import('@/views/admin/Numbers.vue'),
          meta: {
            title: '我的号码',
            subtitle: '已购号码、短信统计与前台公开开关',
          },
        },
        {
          path: 'numbers/:id',
          name: 'numberDetail',
          component: () => import('@/views/admin/NumberDetail.vue'),
          meta: {
            title: '号码详情',
            subtitle: '实时短信、抓取与公开状态',
          },
        },
        {
          path: 'settings',
          name: 'settings',
          component: () => import('@/views/admin/Settings.vue'),
          meta: {
            title: '设置',
            subtitle: '推送、邮箱、轮询与上游参数',
          },
        },
        {
          path: 'logs',
          name: 'logs',
          component: () => import('@/views/admin/Logs.vue'),
          meta: {
            title: '日志',
            subtitle: '后台操作审计时间线',
          },
        },
      ],
    },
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
  if (to.meta.site || to.meta.siteGuest || to.meta.sitePasswordSetup) {
    const site = useSiteAuthStore()
    const isSiteUser = await site.me(false)
    if (to.meta.sitePasswordSetup) {
      if (!isSiteUser) return { name: 'siteLogin', query: { next: '/me' } }
      if (!site.needsPassword) return { name: 'siteMe' }
    }
    if (to.meta.site && !isSiteUser) return { name: 'siteLogin', query: { next: to.fullPath } }
    if (to.meta.siteGuest && isSiteUser) {
      return { name: site.needsPassword ? 'siteSetPassword' : 'siteMe' }
    }
    if (isSiteUser && site.needsPassword && !to.meta.sitePasswordSetup) {
      return { name: 'siteSetPassword', query: { next: to.fullPath === '/shop' ? '/shop' : '/me' } }
    }
  }
  if (to.meta.admin && localStorage.getItem(AUTH_KEY) !== '1') {
    return { name: 'login', query: { next: to.fullPath } }
  }
  return true
})

router.afterEach((to, _from, failure) => {
  if (!failure) document.title = `${to.meta.title ?? '信号簿'} · kaoqySMS`
})

// 部署后旧页面引用的 hash chunk 已不存在：自动刷新一次拿到新版，
// 用 sessionStorage 防死循环（刷新后仍失败就正常报错给用户看）。
router.onError((error) => {
  const message = error instanceof Error ? error.message : String(error)
  const isChunkError = /dynamically imported module|Failed to fetch|Importing a module script failed/i.test(message)
  if (!isChunkError) return
  const KEY = 'kaoqysms_chunk_reload'
  if (sessionStorage.getItem(KEY)) return
  sessionStorage.setItem(KEY, '1')
  window.location.reload()
})

export function markAuthed(v: boolean): void {
  if (v) localStorage.setItem(AUTH_KEY, '1')
  else localStorage.removeItem(AUTH_KEY)
}

// 后台会话过期（任意 /admin 接口 401）：清本地登录标记、提示一次、
// 跳登录并带回跳地址；已在登录页则不重复跳转。
setAdminUnauthorizedHandler(() => {
  const wasAuthed = localStorage.getItem(AUTH_KEY) === '1'
  markAuthed(false)
  const current = router.currentRoute.value
  if (current.name === 'login') return
  if (wasAuthed) useMessage().warning('管理员会话已过期，请重新登录')
  void router.replace({ name: 'login', query: { next: current.fullPath } })
})

export default router

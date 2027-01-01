<template>
  <div class="workspace">
    <a class="skip" href="#admin-content" @click.prevent="content?.focus()">跳到内容</a>
    <aside class="sidebar">
      <div class="side-top">
        <BrandMark to="/admin" />
        <span class="side-index mono" aria-hidden="true">01 / 管理后台</span>
      </div>
      <nav class="side-nav" aria-label="管理后台">
        <section v-for="g in groups" :key="g.label">
          <p class="side-label eyebrow">{{ g.label }}</p>
          <RouterLink v-for="item in g.items" :key="item.to" :to="item.to" class="side-link"
            :class="{ active: item === activeItem }" :aria-current="item === activeItem ? 'page' : undefined"
            @mouseenter="preload(item.to)" @focus="preload(item.to)">
            <span class="side-icon" aria-hidden="true"><Icon :name="item.icon" :size="18" /></span><span class="side-text">{{ item.label }}</span>
          </RouterLink>
        </section>
      </nav>
      <div class="side-footer">
        <div class="operator">
          <span class="initial mono" aria-hidden="true">{{ initial }}</span>
          <span><strong>{{ auth.username || '管理员' }}</strong><small>管理后台</small></span>
        </div>
        <button type="button" class="side-link logout" :disabled="loggingOut" @click="logout">
          <span class="side-icon" aria-hidden="true"><Icon name="logout" :size="17" /></span><span class="side-text">退出登录</span>
        </button>
      </div>
    </aside>

    <div class="workspace-body">
      <header class="bar">
        <div class="bar-inner">
          <BrandMark to="/admin" class="mobile-brand" />
          <p class="trail"><span class="eyebrow">管理后台</span><Icon name="chevronRight" :size="13" /><span>{{ activeItem.label }}</span></p>
          <div class="bar-actions">
            <button type="button" class="btn btn-outline btn-sm palette-trigger" aria-label="快速导航（Ctrl+K）" @click="paletteOpen = true">
              <Icon name="search" :size="15" /><span class="palette-trigger-text">快速导航</span><kbd aria-hidden="true">⌘K</kbd>
            </button>
            <RouterLink to="/" class="btn btn-ghost btn-sm public-link"><Icon name="external" :size="15" />前台</RouterLink>
            <ThemeSwitch />
            <button type="button" class="btn btn-outline btn-sm mobile-menu" aria-label="打开管理导航"
              :aria-expanded="menuOpen" @click="menuOpen = true">
              <Icon name="timeline" :size="18" /><span>菜单</span>
            </button>
          </div>
        </div>
      </header>

      <main id="admin-content" ref="content" class="workspace-main" tabindex="-1">
        <div class="page-head">
          <div class="page-title">
            <p class="eyebrow accent">{{ activeItem.index }} <span aria-hidden="true">/</span> {{ activeItem.section }}</p>
            <h1 class="display-type">{{ title }}</h1>
            <p v-if="subtitle" class="page-intro">{{ subtitle }}</p>
          </div>
          <RouterLink v-if="route.name === 'dashboard'" to="/admin/orders/new" class="btn btn-primary heading-action">
            <Icon name="plus" :size="17" />选号下单
          </RouterLink>
        </div>
        <RouterView v-slot="{ Component }"><component :is="Component" :key="route.path" /></RouterView>
      </main>
    </div>

    <nav class="bottom-nav" aria-label="移动端快捷导航">
      <RouterLink v-for="item in bottomItems" :key="item.to" :to="item.to"
        :class="{ active: item === activeItem }" :aria-current="item === activeItem ? 'page' : undefined">
        <Icon :name="item.icon" :size="19" /><span>{{ item.label }}</span>
      </RouterLink>
      <button type="button" aria-label="打开全部管理导航" @click="menuOpen = true">
        <Icon name="timeline" :size="19" /><span>全部</span>
      </button>
    </nav>

    <CommandPalette v-model="paletteOpen" :items="menu" />
    <AppModal v-model="menuOpen" title="管理导航">
      <nav class="menu-list" aria-label="移动端管理后台">
        <RouterLink v-for="item in menu" :key="item.to" :to="item.to" class="btn btn-outline"
          :aria-current="item === activeItem ? 'page' : undefined" @click="menuOpen = false">
          <Icon :name="item.icon" :size="17" />{{ item.label }}
        </RouterLink>
      </nav>
      <template #footer>
        <RouterLink to="/" class="btn btn-ghost btn-sm" @click="menuOpen = false">返回前台</RouterLink>
        <button type="button" class="btn btn-outline btn-sm" :disabled="loggingOut" @click="logout">退出登录</button>
      </template>
    </AppModal>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import AppModal from '@/components/AppModal.vue'
import CommandPalette from '@/components/CommandPalette.vue'
import BrandMark from '@/components/BrandMark.vue'
import Icon from '@/components/Icon.vue'
import ThemeSwitch from '@/components/ThemeSwitch.vue'
import type { IconName } from '@/components/icons'
import { useAuthStore } from '@/stores/auth'
import { isTypingTarget, nextGoto } from '@/utils/shortcuts'

const menu = [
  { to: '/admin', label: '概览', icon: 'dashboard', section: 'OVERVIEW', index: '01', keywords: 'dashboard home 首页' },
  { to: '/admin/numbers', label: '我的号码', icon: 'phone', section: 'NUMBERS', index: '02', keywords: 'numbers phone 号码' },
  { to: '/admin/accounts', label: '账号池', icon: 'users', section: 'ACCOUNTS', index: '03', keywords: 'accounts 上游 账号' },
  { to: '/admin/orders/new', label: '选号下单', icon: 'plus', section: 'ACQUIRE', index: '04', keywords: 'order new 购买 选号' },
  { to: '/admin/orders', label: '订单', icon: 'receipt', section: 'ORDERS', index: '05', keywords: 'orders 支付' },
  { to: '/admin/redeem-codes', label: '兑换码', icon: 'ticket', section: 'VOUCHERS', index: '06', keywords: 'redeem codes 券' },
  { to: '/admin/site-orders', label: '用户兑换订单', icon: 'gift', section: 'REDEMPTIONS', index: '07', keywords: 'site orders 兑换' },
  { to: '/admin/site-users', label: '站点用户', icon: 'users', section: 'SITE USERS', index: '08', keywords: 'site users 用户 用户列表' },
  { to: '/admin/api-keys', label: 'API Key', icon: 'key', section: 'AGENT ACCESS', index: '09', keywords: 'api keys mcp 密钥' },
  { to: '/admin/proxies', label: 'SOCKS 代理', icon: 'globe', section: 'PROXIES', index: '10', keywords: 'proxies proxy 代理' },
  { to: '/admin/settings', label: '设置', icon: 'sliders', section: 'SETTINGS', index: '11', keywords: 'settings 配置' },
  { to: '/admin/logs', label: '日志', icon: 'timeline', section: 'AUDIT', index: '12', keywords: 'logs audit 审计' },
] as const satisfies readonly { to: string; label: string; icon: IconName; section: string; index: string; keywords: string }[]
const groups = [
  { label: '管理后台', items: menu.slice(0, 5) },
  { label: '站点用户', items: menu.slice(5, 9) },
  { label: '系统', items: menu.slice(9) },
]
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const loggingOut = ref(false)
const menuOpen = ref(false)
const paletteOpen = ref(false)
const content = ref<HTMLElement | null>(null)
const activeItem = computed(() => menu.find(item => route.path === item.to ||
  (item.to === '/admin/numbers' && route.name === 'numberDetail')) ?? menu[0])
const title = computed(() => String(route.meta.title ?? activeItem.value.label))
const subtitle = computed(() => String(route.meta.subtitle ?? ''))
const initial = computed(() => Array.from(auth.username || 'A')[0].toUpperCase())
const bottomItems = [menu[0], menu[1], menu[3], menu[4]]

// g + 字母两段式导航（g d 概览 / g n 号码 / g a 账号 / g o 选号 / g r 订单 / g s 设置 / g l 日志）
let gotoPending = false
let gotoTimer: number | undefined
function onShortcutKey(event: KeyboardEvent) {
  if (event.ctrlKey || event.metaKey || event.altKey || isTypingTarget(event.target)) return
  // / 聚焦本页搜索框（各列表页统一的搜索输入）
  if (event.key === '/') {
    const input = content.value?.querySelector<HTMLInputElement>(
      'input[type="search"], input[placeholder*="搜索"], input[placeholder*="筛选"]')
    if (input) { event.preventDefault(); input.focus(); input.select() }
    return
  }
  const result = nextGoto(gotoPending, event.key)
  gotoPending = result.pending
  window.clearTimeout(gotoTimer)
  if (gotoPending) gotoTimer = window.setTimeout(() => { gotoPending = false }, 900)
  if (result.to && result.to !== route.path) void router.push(result.to)
}

// hover/focus 意图预加载：鼠标移到菜单项即下载该页 chunk，点击时已就绪
const preloaders: Record<string, () => Promise<unknown>> = {
  '/admin': () => import('@/views/admin/Dashboard.vue'),
  '/admin/numbers': () => import('@/views/admin/Numbers.vue'),
  '/admin/accounts': () => import('@/views/admin/Accounts.vue'),
  '/admin/orders/new': () => import('@/views/admin/OrderNew.vue'),
  '/admin/orders': () => import('@/views/admin/Orders.vue'),
  '/admin/redeem-codes': () => import('@/views/admin/RedeemCodes.vue'),
  '/admin/site-orders': () => import('@/views/admin/SiteOrders.vue'),
  '/admin/site-users': () => import('@/views/admin/SiteUsers.vue'),
  '/admin/api-keys': () => import('@/views/admin/ApiKeys.vue'),
  '/admin/proxies': () => import('@/views/admin/Proxies.vue'),
  '/admin/settings': () => import('@/views/admin/Settings.vue'),
  '/admin/logs': () => import('@/views/admin/Logs.vue'),
}
const preloaded = new Set<string>()
function preload(to: string) {
  if (preloaded.has(to) || !preloaders[to]) return
  preloaded.add(to)
  void preloaders[to]().catch(() => preloaded.delete(to))
}

async function logout() {
  if (loggingOut.value) return
  loggingOut.value = true
  try {
    await auth.logout()
    menuOpen.value = false
    await router.replace('/admin/login')
  } finally { loggingOut.value = false }
}
onMounted(() => {
  window.addEventListener('keydown', onShortcutKey)
  if (!auth.checked) void auth.me()
  // 空闲时预取常用管理页 chunk，点导航不再等下载；失败静默（真导航时再加载）。
  const prefetch = () => {
    void import('@/views/admin/Numbers.vue').catch(() => {})
    void import('@/views/admin/OrderNew.vue').catch(() => {})
    void import('@/views/admin/Accounts.vue').catch(() => {})
    void import('@/views/admin/Orders.vue').catch(() => {})
  }
  const idle = (window as { requestIdleCallback?: (cb: () => void, opts?: { timeout: number }) => number }).requestIdleCallback
  if (idle) idle(prefetch, { timeout: 4000 })
  else window.setTimeout(prefetch, 2500)
})
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onShortcutKey)
  window.clearTimeout(gotoTimer)
})
</script>

<style scoped>
.workspace { display: grid; grid-template-columns: var(--sidebar-w) minmax(0, 1fr); min-height: 100vh; }
.sidebar {
  position: sticky; top: 0; height: 100vh; height: 100dvh; display: flex; flex-direction: column;
  min-width: 0; overflow: hidden; padding: 22px 18px 14px; color: var(--desk-ink); background: var(--desk);
  --logo-ink: var(--desk-ink); --logo-dim: var(--desk-dim); --logo-bg: var(--desk-soft); --focus-color: var(--desk-signal);
}
.side-top { display: grid; gap: 20px; padding: 0 8px 18px; border-bottom: 1px solid var(--desk-line); }
.side-index { color: var(--desk-dim); font-size: var(--fs-10); letter-spacing: .06em; white-space: nowrap; }
.side-nav {
  display: grid; align-content: start; gap: 18px; flex: 1; min-height: 0;
  overflow-y: auto; overflow-x: hidden; padding: 16px 2px;
  scrollbar-width: thin; scrollbar-color: var(--desk-line) transparent;
}
.side-nav section { display: grid; gap: 3px; min-width: 0; }
.side-label { padding: 0 12px 5px; color: var(--desk-dim); white-space: nowrap; }
.side-link {
  width: 100%; min-width: 0; min-height: 44px; display: flex; align-items: center; gap: 12px; position: relative;
  padding: 8px 12px; border: 1px solid transparent; border-radius: var(--r-sm); background: transparent; color: var(--desk-ink);
  text-align: left; font-size: var(--fs-14, 14px); line-height: 1.4; cursor: pointer;
}
.side-icon { flex: none; width: 20px; display: grid; place-items: center; }
.side-text { flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.side-link:hover { background: var(--desk-soft); }
.side-link.active {
  background: var(--desk-soft); border-color: var(--desk-line);
  color: var(--desk-signal); font-weight: 700;
}
.side-link.active::before {
  content: ''; position: absolute; left: 0; top: 9px; bottom: 9px; width: 3px;
  border-radius: 0 3px 3px 0; background: currentColor;
}
.side-link.active::after { content: ''; flex: none; width: 5px; height: 5px; background: currentColor; }
.side-footer { padding-top: 12px; border-top: 1px solid var(--desk-line); }
.operator { display: flex; gap: 10px; align-items: center; min-width: 0; padding: 0 8px 6px; }
.operator span + span { display: grid; min-width: 0; }
.operator strong { font-size: var(--fs-13); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.operator small, .logout { color: var(--desk-dim); }
.initial { display: grid; place-items: center; width: 32px; height: 32px; flex: none; border: 1px solid var(--desk-line); border-radius: var(--r-sm); color: var(--desk-signal); }
.workspace-body { min-width: 0; }
.bar { background: var(--surface); border-bottom: 1px solid var(--line); }
.bar-inner, .workspace-main { width: min(100%, 1360px); margin-inline: auto; padding-inline: clamp(16px, 3.6vw, 48px); }
.bar-inner { min-height: var(--header-h); display: flex; justify-content: space-between; gap: 10px; align-items: center; }
.trail, .bar-actions { min-width: 0; display: flex; align-items: center; gap: 10px; }
.trail { font-size: var(--fs-13); color: var(--ink-2); }
.mobile-brand, .mobile-menu { display: none; }
.palette-trigger kbd { padding: 1px 5px; border: 1px solid var(--line-strong); border-bottom-width: 2px; border-radius: var(--r-xs); font: var(--fs-10) var(--font-mono); color: var(--ink-3); }
@media (max-width: 640px) { .palette-trigger-text, .palette-trigger kbd { display: none; } }
.workspace-main { padding-block: clamp(25px, 4.2vw, 54px) 64px; }
.page-head { display: flex; justify-content: space-between; align-items: end; flex-wrap: wrap; gap: 14px 20px; border-bottom: 1px solid var(--line-strong); padding-bottom: clamp(14px, 2.1vw, 26px); margin-bottom: clamp(17px, 2.2vw, 28px); }
.page-title { min-width: 0; }
.page-title h1 { font-size: clamp(2.1rem, 4vw, 3.35rem); margin: 6px 0 8px; }
.page-intro { color: var(--ink-3); font-size: var(--fs-13); }
.menu-list { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.menu-list .btn { justify-content: start; }
.menu-list [aria-current='page'] { background: var(--acc-soft); border-color: var(--acc); color: var(--acc); }
@media (max-width: 950px) {
  .workspace { grid-template-columns: minmax(0, 1fr); }
  .sidebar, .trail { display: none; }
  .mobile-brand, .mobile-menu { display: inline-flex; }
  .bar-inner { min-height: 62px; }
}
@media (max-width: 460px) { .public-link { display: none; } .bar-actions { gap: 6px; } }
.bottom-nav { display: none; }
@media (max-width: 950px) {
  .workspace-main { padding-bottom: calc(84px + env(safe-area-inset-bottom)); }
  .bottom-nav {
    position: fixed; inset: auto 0 0; z-index: var(--z-header);
    display: grid; grid-template-columns: repeat(5, minmax(0, 1fr));
    padding: 6px 6px calc(6px + env(safe-area-inset-bottom));
    border-top: 1px solid var(--line); background: var(--surface);
  }
  .bottom-nav a, .bottom-nav button {
    min-height: 52px; display: grid; place-items: center; align-content: center; gap: 2px;
    border: 0; border-radius: var(--r-sm); background: transparent; color: var(--ink-3);
    font-size: var(--fs-10); font-weight: var(--fw-medium); cursor: pointer;
    -webkit-tap-highlight-color: transparent;
  }
  .bottom-nav a.active { color: var(--acc-ink); background: var(--acc-soft); font-weight: var(--fw-bold); }
  .bottom-nav a:active, .bottom-nav button:active { background: var(--muted-surface); }
}
</style>

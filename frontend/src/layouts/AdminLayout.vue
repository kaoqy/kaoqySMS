<template>
  <div class="workspace">
    <a class="skip" href="#admin-content" @click.prevent="content?.focus()">跳到内容</a>
    <aside class="sidebar">
      <div class="side-top">
        <BrandMark to="/admin" />
        <span class="side-index mono" aria-hidden="true">01 / 私有工作区</span>
      </div>
      <nav class="side-nav" aria-label="管理后台">
        <section v-for="g in groups" :key="g.label">
          <p class="side-label eyebrow">{{ g.label }}</p>
          <RouterLink v-for="item in g.items" :key="item.to" :to="item.to" class="side-link"
            :class="{ active: item === activeItem }" :aria-current="item === activeItem ? 'page' : undefined">
            <Icon :name="item.icon" :size="18" />{{ item.label }}
          </RouterLink>
        </section>
      </nav>
      <div class="side-footer">
        <div class="operator">
          <span class="initial mono" aria-hidden="true">{{ initial }}</span>
          <span><strong>{{ auth.username || '管理员' }}</strong><small>管理工作区</small></span>
        </div>
        <button type="button" class="side-link logout" :disabled="loggingOut" @click="logout">
          <Icon name="logout" :size="17" />退出登录
        </button>
      </div>
    </aside>

    <div class="workspace-body">
      <header class="bar">
        <div class="bar-inner">
          <BrandMark to="/admin" class="mobile-brand" />
          <p class="trail"><span class="eyebrow">管理后台</span><Icon name="chevronRight" :size="13" /><span>{{ activeItem.label }}</span></p>
          <div class="bar-actions">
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
import { computed, onMounted, ref } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import AppModal from '@/components/AppModal.vue'
import BrandMark from '@/components/BrandMark.vue'
import Icon from '@/components/Icon.vue'
import ThemeSwitch from '@/components/ThemeSwitch.vue'
import type { IconName } from '@/components/icons'
import { useAuthStore } from '@/stores/auth'

const menu = [
  { to: '/admin', label: '概览', icon: 'dashboard', section: 'OVERVIEW', index: '01' },
  { to: '/admin/numbers', label: '我的号码', icon: 'phone', section: 'NUMBERS', index: '02' },
  { to: '/admin/accounts', label: '账号池', icon: 'users', section: 'ACCOUNTS', index: '03' },
  { to: '/admin/orders/new', label: '选号下单', icon: 'plus', section: 'ACQUIRE', index: '04' },
  { to: '/admin/orders', label: '订单', icon: 'receipt', section: 'ORDERS', index: '05' },
  { to: '/admin/redeem-codes', label: '兑换码', icon: 'ticket', section: 'VOUCHERS', index: '06' },
  { to: '/admin/site-orders', label: '用户兑换订单', icon: 'gift', section: 'REDEMPTIONS', index: '07' },
  { to: '/admin/site-users', label: '用户列表', icon: 'users', section: 'SITE USERS', index: '08' },
  { to: '/admin/api-keys', label: 'API Key', icon: 'key', section: 'AGENT ACCESS', index: '09' },
  { to: '/admin/proxies', label: 'SOCKS 代理', icon: 'globe', section: 'PROXIES', index: '10' },
  { to: '/admin/settings', label: '设置', icon: 'sliders', section: 'SETTINGS', index: '11' },
  { to: '/admin/logs', label: '日志', icon: 'timeline', section: 'AUDIT', index: '12' },
] as const satisfies readonly { to: string; label: string; icon: IconName; section: string; index: string }[]
const groups = [
  { label: '工作台', items: menu.slice(0, 5) },
  { label: '站点用户', items: menu.slice(5, 9) },
  { label: '系统', items: menu.slice(9) },
]
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const loggingOut = ref(false)
const menuOpen = ref(false)
const content = ref<HTMLElement | null>(null)
const activeItem = computed(() => menu.find(item => route.path === item.to ||
  (item.to === '/admin/numbers' && route.name === 'numberDetail')) ?? menu[0])
const title = computed(() => String(route.meta.title ?? activeItem.value.label))
const subtitle = computed(() => String(route.meta.subtitle ?? ''))
const initial = computed(() => Array.from(auth.username || 'A')[0].toUpperCase())

async function logout() {
  if (loggingOut.value) return
  loggingOut.value = true
  try {
    await auth.logout()
    menuOpen.value = false
    await router.replace('/admin/login')
  } finally { loggingOut.value = false }
}
onMounted(() => { if (!auth.checked) void auth.me() })
</script>

<style scoped>
.workspace { display: grid; grid-template-columns: var(--sidebar-w) minmax(0, 1fr); min-height: 100vh; }
.sidebar {
  position: sticky; top: 0; height: 100vh; height: 100dvh; display: flex; flex-direction: column;
  min-width: 0; padding: 22px 16px 14px; color: var(--desk-ink); background: var(--desk);
  --logo-ink: var(--desk-ink); --logo-dim: var(--desk-dim); --logo-bg: var(--desk-soft); --focus-color: var(--desk-signal);
}
.side-top { display: grid; gap: 20px; padding: 0 6px 18px; border-bottom: 1px solid var(--desk-line); }
.side-index { color: var(--desk-dim); font-size: var(--fs-10); letter-spacing: .06em; }
.side-nav { display: grid; align-content: start; gap: 16px; flex: 1; overflow: auto; padding: 16px 4px; }
.side-nav section { display: grid; gap: 3px; }
.side-label { padding: 0 9px 4px; color: var(--desk-dim); }
.side-link {
  width: 100%; min-height: 44px; display: flex; align-items: center; gap: 11px; position: relative;
  padding: 7px 10px; border: 0; border-radius: var(--r-sm); background: transparent; color: var(--desk-ink);
  text-align: left; font-size: var(--fs-13); cursor: pointer;
}
.side-link:hover, .side-link.active { background: var(--desk-soft); }
.side-link.active { color: var(--desk-signal); font-weight: 700; }
.side-link.active::after { content: ''; position: absolute; right: 9px; width: 5px; height: 5px; background: currentColor; }
.side-footer { padding-top: 12px; border-top: 1px solid var(--desk-line); }
.operator { display: flex; gap: 9px; align-items: center; min-width: 0; padding: 0 6px 6px; }
.operator span + span { display: grid; min-width: 0; }
.operator strong { font-size: var(--fs-13); overflow: hidden; text-overflow: ellipsis; }
.operator small, .logout { color: var(--desk-dim); }
.initial { display: grid; place-items: center; width: 32px; height: 32px; flex: none; border: 1px solid var(--desk-line); border-radius: var(--r-sm); color: var(--desk-signal); }
.workspace-body { min-width: 0; }
.bar { background: var(--surface); border-bottom: 1px solid var(--line); }
.bar-inner, .workspace-main { width: min(100%, 1360px); margin-inline: auto; padding-inline: clamp(16px, 3.6vw, 48px); }
.bar-inner { min-height: var(--header-h); display: flex; justify-content: space-between; gap: 10px; align-items: center; }
.trail, .bar-actions { min-width: 0; display: flex; align-items: center; gap: 10px; }
.trail { font-size: var(--fs-13); color: var(--ink-2); }
.mobile-brand, .mobile-menu { display: none; }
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
</style>

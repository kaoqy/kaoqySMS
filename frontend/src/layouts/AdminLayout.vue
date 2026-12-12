<template>
  <div class="shell">
    <aside class="side">
      <BrandMark to="/admin" sub="管理后台" />

      <nav class="side-nav" aria-label="后台导航">
        <span class="side-label">工作台</span>
        <RouterLink
          v-for="item in menu"
          :key="item.to"
          :to="item.to"
          class="nav-item"
          :class="{ active: isActive(item.to) }"
          :aria-current="isActive(item.to) ? 'page' : undefined"
        >
          <span class="nav-ico"><Icon :name="item.icon" :size="17" /></span>
          <span class="nav-txt">{{ item.label }}</span>
        </RouterLink>
      </nav>

      <div class="side-foot">
        <div class="who">
          <span class="avatar" aria-hidden="true">{{ initial }}</span>
          <span class="who-txt">
            <strong>{{ auth.username || '管理员' }}</strong>
            <span class="faint">已登录</span>
          </span>
        </div>
        <div class="side-actions">
          <a class="btn btn-ghost btn-sm" href="/" target="_blank" rel="noopener">
            <Icon name="external" :size="14" />
            前台
          </a>
          <button
            type="button"
            class="btn btn-ghost btn-sm"
            :disabled="loggingOut"
            @click="logout"
          >
            <span v-if="loggingOut" class="spin" aria-hidden="true" />
            <Icon v-else name="logout" :size="14" />
            退出
          </button>
        </div>
      </div>
    </aside>

    <div class="body">
      <header class="top">
        <div class="top-inner">
          <BrandMark to="/admin" sub="" class="top-brand" />
          <nav class="crumbs" aria-label="面包屑">
            <span class="faint">后台</span>
            <span class="sep" aria-hidden="true">/</span>
            <span class="faint">{{ group }}</span>
            <span class="sep" aria-hidden="true">/</span>
            <strong>{{ title }}</strong>
          </nav>
          <div class="top-actions">
            <RouterLink to="/admin/orders/new" class="btn btn-primary btn-sm">
              <Icon name="plus" :size="14" />
              选号下单
            </RouterLink>
          </div>
        </div>

        <nav class="m-nav" aria-label="后台导航（移动端）">
          <RouterLink
            v-for="item in menu"
            :key="item.to"
            :to="item.to"
            class="m-pill"
            :class="{ active: isActive(item.to) }"
            :aria-current="isActive(item.to) ? 'page' : undefined"
          >
            {{ item.label }}
          </RouterLink>
        </nav>
      </header>

      <main class="content">
        <div class="page-head">
          <div class="titles">
            <h1>{{ title }}</h1>
            <p v-if="subtitle">{{ subtitle }}</p>
          </div>
          <div class="page-meta">
            <span class="pulse-dot" aria-hidden="true" />
            <span class="mono">{{ auth.username || 'admin' }}</span>
          </div>
        </div>

        <RouterView v-slot="{ Component }">
          <Transition name="page" mode="out-in">
            <component :is="Component" :key="route.path" />
          </Transition>
        </RouterView>
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import BrandMark from '@/components/BrandMark.vue'
import Icon from '@/components/Icon.vue'
import type { IconName } from '@/components/icons'
import { useAuthStore } from '@/stores/auth'

interface MenuItem {
  to: string
  label: string
  icon: IconName
  group: string
}

const menu: MenuItem[] = [
  { to: '/admin', label: '概览', icon: 'dashboard', group: '概览' },
  { to: '/admin/accounts', label: '账号池', icon: 'users', group: '运营' },
  { to: '/admin/orders/new', label: '选号下单', icon: 'plus', group: '运营' },
  { to: '/admin/orders', label: '订单', icon: 'receipt', group: '运营' },
  { to: '/admin/numbers', label: '我的号码', icon: 'phone', group: '运营' },
  { to: '/admin/settings', label: '设置', icon: 'sliders', group: '系统' },
  { to: '/admin/logs', label: '日志', icon: 'timeline', group: '系统' },
]

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const loggingOut = ref(false)

function isActive(to: string): boolean {
  if (to === '/admin') return route.path === '/admin'
  return route.path.startsWith(to)
}

const activeItem = computed<MenuItem>(() => menu.find((m) => isActive(m.to)) ?? menu[0])
const title = computed(() => String(route.meta.title ?? activeItem.value.label))
const subtitle = computed(() => String(route.meta.subtitle ?? ''))
const group = computed(() => activeItem.value.group)
const initial = computed(() => (auth.username || 'A').slice(0, 1).toUpperCase())

async function logout() {
  if (loggingOut.value) return
  loggingOut.value = true
  try {
    await auth.logout()
    await router.push('/admin/login')
  } finally {
    loggingOut.value = false
  }
}

onMounted(() => {
  if (!auth.checked) void auth.me()
})
</script>

<style scoped>
.shell {
  display: grid;
  grid-template-columns: 244px minmax(0, 1fr);
  min-height: 100vh;
}

/* ---------- sidebar ---------- */

.side {
  position: sticky;
  top: 0;
  height: 100vh;
  display: flex;
  flex-direction: column;
  gap: 18px;
  padding: 20px 16px;
  border-right: 1px solid var(--line);
  background: linear-gradient(180deg, rgba(255, 255, 255, 0.035), transparent 46%);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
}

.side-nav {
  display: flex;
  flex-direction: column;
  gap: 2px;
  flex: 1;
  overflow-y: auto;
}

.side-label {
  padding: 6px 10px 8px;
  font-size: 10.5px;
  font-weight: 700;
  letter-spacing: 0.12em;
  color: var(--text-faint);
  text-transform: uppercase;
}

.nav-item {
  position: relative;
  display: flex;
  align-items: center;
  gap: 10px;
  height: 38px;
  padding: 0 10px;
  border-radius: var(--r-sm);
  color: var(--text-dim);
  font-size: 13.5px;
  font-weight: 500;
  transition: background var(--t), color var(--t);
}

.nav-item:hover {
  background: var(--panel-2);
  color: var(--text);
}

.nav-item.active {
  background: var(--brand-soft);
  color: var(--text);
  font-weight: 600;
}

.nav-item.active::before {
  content: '';
  position: absolute;
  left: 0;
  top: 9px;
  bottom: 9px;
  width: 3px;
  border-radius: 0 3px 3px 0;
  background: var(--grad);
}

.nav-ico {
  color: var(--text-faint);
  transition: color var(--t);
}

.nav-item:hover .nav-ico,
.nav-item.active .nav-ico {
  color: var(--brand);
}

.nav-txt {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.side-foot {
  border-top: 1px solid var(--line);
  padding-top: 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.who {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.avatar {
  width: 30px;
  height: 30px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: 9px;
  background: var(--grad-soft);
  border: 1px solid var(--line);
  color: var(--brand);
  font-family: var(--font-mono);
  font-size: 12.5px;
  font-weight: 700;
}

.who-txt {
  display: flex;
  flex-direction: column;
  line-height: 1.25;
  min-width: 0;
}

.who-txt strong {
  font-size: 12.5px;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.who-txt .faint {
  font-size: 10.5px;
}

.side-actions {
  display: flex;
  gap: 4px;
}

.side-actions .btn {
  flex: 1;
  padding: 0 8px;
}

/* ---------- top bar ---------- */

.body {
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.top {
  position: sticky;
  top: 0;
  z-index: 25;
  border-bottom: 1px solid var(--line);
  background: var(--head-bg);
  backdrop-filter: blur(16px) saturate(150%);
  -webkit-backdrop-filter: blur(16px) saturate(150%);
}

.top-inner {
  display: flex;
  align-items: center;
  gap: 16px;
  height: 58px;
  padding: 0 clamp(16px, 3vw, 32px);
}

.top-brand {
  display: none;
}

.crumbs {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 12px;
  min-width: 0;
}

.crumbs strong {
  color: var(--text);
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sep {
  color: var(--text-faint);
  opacity: 0.6;
}

.top-actions {
  margin-left: auto;
  display: flex;
  align-items: center;
  gap: 8px;
}

.m-nav {
  display: none;
  gap: 6px;
  padding: 0 clamp(16px, 3vw, 32px) 10px;
  overflow-x: auto;
  scrollbar-width: none;
}

.m-nav::-webkit-scrollbar {
  display: none;
}

.m-pill {
  flex: none;
  padding: 6px 13px;
  border-radius: var(--r-full);
  border: 1px solid var(--line);
  background: var(--panel-2);
  font-size: 12.5px;
  color: var(--text-dim);
  white-space: nowrap;
  transition: background var(--t), color var(--t), border-color var(--t);
}

.m-pill.active {
  background: var(--brand-soft);
  border-color: rgba(99, 102, 241, 0.32);
  color: var(--brand);
  font-weight: 600;
}

/* ---------- content ---------- */

.content {
  width: 100%;
  max-width: 1240px;
  margin: 0 auto;
  padding: 22px clamp(16px, 3vw, 32px) 72px;
}

.page-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 18px;
}

.titles h1 {
  font-size: 23px;
  font-weight: 700;
  letter-spacing: -0.025em;
  line-height: 1.2;
}

.titles p {
  margin-top: 5px;
  font-size: 12.5px;
  color: var(--text-faint);
}

.page-meta {
  display: flex;
  align-items: center;
  gap: 7px;
  height: 28px;
  padding: 0 11px;
  border-radius: var(--r-full);
  border: 1px solid var(--line);
  background: var(--panel-2);
  font-size: 11.5px;
  color: var(--text-dim);
  flex: none;
}

@media (max-width: 1023px) {
  .shell {
    grid-template-columns: 1fr;
  }

  .side {
    display: none;
  }

  .top-brand {
    display: inline-flex;
  }

  .crumbs {
    display: none;
  }

  .m-nav {
    display: flex;
  }

  .titles h1 {
    font-size: 20px;
  }

  .page-meta {
    display: none;
  }
}
</style>

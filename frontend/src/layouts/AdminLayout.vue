<template>
  <div class="page">
    <header class="spread header">
      <div class="row">
        <span class="title">kaoqySMS</span>
        <span class="muted badge">管理后台</span>
      </div>
      <div class="row">
        <n-button size="tiny" quaternary tag="a" href="/">前台</n-button>
        <n-button size="tiny" quaternary @click="logout">退出</n-button>
      </div>
    </header>
    <nav class="nav">
      <router-link v-for="item in menu" :key="item.to" :to="item.to" class="nav-link"
                   :class="{ active: isActive(item.to) }">
        {{ item.label }}
      </router-link>
    </nav>
    <router-view />
  </div>
</template>

<script setup lang="ts">
import { NButton } from 'naive-ui'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const menu = [
  { to: '/admin', label: '概览' },
  { to: '/admin/accounts', label: '账号池' },
  { to: '/admin/orders/new', label: '选号下单' },
  { to: '/admin/orders', label: '订单' },
  { to: '/admin/numbers', label: '我的号码' },
  { to: '/admin/settings', label: '设置' },
  { to: '/admin/logs', label: '日志' },
]

function isActive(to: string): boolean {
  if (to === '/admin') return route.path === '/admin'
  return route.path.startsWith(to)
}

async function logout() {
  await auth.logout()
  void router.push('/admin/login')
}
</script>

<style scoped>
.header { padding: 8px 0 12px; }
.title { font-size: 18px; font-weight: 700; }
.badge { font-size: 12px; }
.nav {
  display: flex; gap: 6px; overflow-x: auto; padding-bottom: 12px;
  border-bottom: 1px solid var(--line); margin-bottom: 16px;
}
.nav-link {
  padding: 6px 12px; border-radius: 999px; font-size: 14px;
  color: var(--muted); text-decoration: none; white-space: nowrap;
}
.nav-link.active { background: rgba(37, 99, 235, 0.12); color: var(--brand); font-weight: 600; }
</style>

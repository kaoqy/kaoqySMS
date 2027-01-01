<template>
  <div class="public-shell">
    <a class="skip" href="#public-content" @click.prevent="content?.focus()">跳到内容</a>
    <header class="public-top">
      <div class="public-width top-inner">
        <BrandMark />
        <nav aria-label="前台导航">
          <RouterLink to="/" class="top-link" exact-active-class="current">号码目录</RouterLink>
          <RouterLink to="/shop" class="top-link" exact-active-class="current">号码兑换</RouterLink>
          <template v-if="site.username">
            <RouterLink to="/me" class="top-link" exact-active-class="current">我的工作台</RouterLink>
            <span class="viewer mono" :title="site.username">{{ site.username }}</span>
            <button type="button" class="btn btn-ghost btn-sm" :disabled="loggingOut" @click="logout">退出</button>
          </template>
          <template v-else>
            <RouterLink to="/login" class="top-link">登录</RouterLink>
            <RouterLink to="/register" class="btn btn-outline btn-sm">注册</RouterLink>
          </template>
          <ThemeSwitch variant="toggle" />
        </nav>
      </div>
    </header>

    <main id="public-content" ref="content" tabindex="-1" class="public-width public-content">
      <p v-if="logoutError" class="notice bad exit-error" role="alert">{{ logoutError }}</p>
      <RouterView v-slot="{ Component }"><component :is="Component" :key="route.path" /></RouterView>
    </main>

    <footer class="public-footer">
      <div class="public-width foot-inner">
        <span class="foot-mark mono">kaoqySMS / SIGNAL DESK</span>
        <span>公开目录仅展示管理员主动公开的号码与短信。</span>
        <RouterLink to="/admin" class="inline-link admin-link"><Icon name="lock" :size="14" />管理后台</RouterLink>
      </div>
    </footer>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'
import { ApiError } from '@/api/client'
import { useSiteAuthStore } from '@/stores/siteAuth'
import BrandMark from '@/components/BrandMark.vue'
import Icon from '@/components/Icon.vue'
import ThemeSwitch from '@/components/ThemeSwitch.vue'

const content = ref<HTMLElement | null>(null)
const route = useRoute()
const router = useRouter()
const site = useSiteAuthStore()
const loggingOut = ref(false)
const logoutError = ref('')

async function logout() {
  if (loggingOut.value) return
  loggingOut.value = true
  logoutError.value = ''
  try {
    await site.logout()
    if (route.meta.site) await router.replace('/')
    content.value?.focus()
  } catch (err) {
    logoutError.value = err instanceof ApiError ? err.message : '退出失败，请重试。'
  } finally { loggingOut.value = false }
}

onMounted(() => { void site.me(false) })
</script>

<style scoped>
.public-shell { display: flex; flex-direction: column; min-height: 100vh; min-height: 100dvh; }
.public-width { width: min(100%, var(--maxw)); margin-inline: auto; padding-inline: clamp(15px, 4vw, 42px); }
.public-top { border-bottom: 1px solid var(--line); background: var(--surface); }
.top-inner { display: flex; gap: 8px 12px; justify-content: space-between; align-items: center; flex-wrap: wrap; min-height: var(--header-h); }
nav { display: flex; flex-wrap: wrap; align-items: center; gap: 2px 8px; min-width: 0; }
.viewer { color: var(--ink-3); font-size: var(--fs-12); max-width: 18ch; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.exit-error { margin-bottom: 12px; }
.admin-link { display: inline-flex; gap: 6px; align-items: center; min-height: 44px; }
.top-link { align-content: center; min-height: 44px; padding: 0 12px; border-bottom: 2px solid transparent; color: var(--ink-2); font-size: var(--fs-13); }
.top-link:hover, .top-link.current { color: var(--acc); }
.top-link.current { border-bottom-color: var(--acc); font-weight: 650; }
.public-content { flex: 1; padding-block: clamp(22px, 4.1vw, 52px) clamp(42px, 6vw, 75px); }
.public-footer { border-top: 1px solid var(--line); }
.foot-inner { min-height: 66px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 5px 12px; padding-block: 14px; color: var(--ink-3); font-size: var(--fs-12); }
.foot-mark { letter-spacing: .09em; }
@media (max-width: 650px) {
  .top-inner { padding-block: 9px 3px; }
  nav { flex: 1 0 100%; column-gap: 4px; }
  .top-link { padding-inline: 6px; }
  .viewer { max-width: 13ch; }
  nav > :last-child { margin-left: auto; }
  .foot-inner { flex-direction: column; align-items: flex-start; }
}
</style>

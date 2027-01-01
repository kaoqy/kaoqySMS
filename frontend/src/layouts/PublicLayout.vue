<template>
  <div class="public-shell">
    <a class="skip" href="#public-content" @click.prevent="content?.focus()">跳到内容</a>
    <header class="public-top" :class="{ scrolled }">
      <div class="public-width top-inner">
        <BrandMark />
        <nav class="main-nav" aria-label="前台导航">
          <RouterLink to="/" class="top-link" exact-active-class="current">号码目录</RouterLink>
          <RouterLink to="/shop" class="top-link" exact-active-class="current">号码兑换</RouterLink>
          <RouterLink v-if="site.username" to="/me" class="top-link" exact-active-class="current">我的工作台</RouterLink>
        </nav>
        <div class="top-tools">
          <template v-if="site.username">
            <RouterLink to="/me" class="viewer-chip" :title="site.username" :aria-label="`我的工作台（${site.username}）`">
              <span class="avatar" aria-hidden="true">{{ site.username.slice(0, 1).toUpperCase() }}</span>
              <span class="viewer mono">{{ site.username }}</span>
            </RouterLink>
            <button type="button" class="btn btn-ghost btn-sm logout-btn" :disabled="loggingOut" @click="logout">退出</button>
          </template>
          <template v-else>
            <RouterLink to="/login" class="top-link login-link">登录</RouterLink>
            <RouterLink to="/register" class="btn btn-primary btn-sm register-btn">注册</RouterLink>
          </template>
          <ThemeSwitch variant="toggle" />
        </div>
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
import { onMounted, onUnmounted, ref } from 'vue'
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
const scrolled = ref(false)
function onScroll() { scrolled.value = window.scrollY > 8 }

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

onMounted(() => { void site.me(false); onScroll(); window.addEventListener('scroll', onScroll, { passive: true }) })
onUnmounted(() => window.removeEventListener('scroll', onScroll))
</script>

<style scoped>
.public-shell { display: flex; flex-direction: column; min-height: 100vh; min-height: 100dvh; }
.public-width { width: min(100%, var(--maxw)); margin-inline: auto; padding-inline: clamp(15px, 4vw, 42px); }
.public-top {
  position: sticky; top: 0; z-index: var(--z-header);
  border-bottom: 1px solid color-mix(in srgb, var(--line) 72%, transparent);
  background: color-mix(in srgb, var(--surface) 86%, transparent);
  backdrop-filter: blur(14px) saturate(1.25); -webkit-backdrop-filter: blur(14px) saturate(1.25);
  transition: box-shadow var(--t), background var(--t);
}
.public-top.scrolled { background: color-mix(in srgb, var(--surface) 94%, transparent); box-shadow: 0 10px 30px rgb(24 47 39 / 9%); }
.top-inner { display: flex; gap: 10px 18px; justify-content: space-between; align-items: center; min-height: 60px; }
.main-nav {
  display: flex; align-items: center; gap: 3px; padding: 4px; min-width: 0;
  border: 1px solid var(--line); border-radius: var(--r-full); background: var(--muted-surface);
}
.top-link {
  display: inline-flex; align-items: center; justify-content: center; min-height: 38px; padding: 0 15px;
  border-radius: var(--r-full); color: var(--ink-2); font-size: var(--fs-13); font-weight: 600; white-space: nowrap;
  transition: background var(--t), color var(--t), box-shadow var(--t);
}
.top-link:hover { color: var(--ink-1); background: color-mix(in srgb, var(--surface) 72%, transparent); }
.top-link.current { color: var(--on-acc); background: var(--acc); box-shadow: var(--sh-1); }
.top-tools { display: flex; align-items: center; gap: 6px; min-width: 0; }
.viewer-chip {
  display: inline-flex; align-items: center; gap: 8px; min-height: 40px; padding: 3px 12px 3px 4px;
  border: 1px solid var(--line); border-radius: var(--r-full); background: var(--surface);
}
.viewer-chip:hover { border-color: var(--acc-line); background: var(--acc-soft-2); }
.avatar {
  display: grid; place-items: center; width: 32px; height: 32px; flex: none; border-radius: 50%;
  color: var(--desk-signal); background: var(--desk); font-weight: 750; font-size: var(--fs-13);
}
.viewer { color: var(--ink-1); font-size: var(--fs-12); font-weight: 650; max-width: 16ch; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.register-btn { border-radius: var(--r-full); padding-inline: 16px; }
.exit-error { margin-bottom: 12px; }
.admin-link { display: inline-flex; gap: 6px; align-items: center; min-height: 44px; }
.public-content { flex: 1; padding-block: clamp(14px, 3vw, 36px) clamp(36px, 5vw, 64px); }
.public-footer { border-top: 1px solid var(--line); background: color-mix(in srgb, var(--surface) 55%, transparent); }
.foot-inner { min-height: 66px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 5px 12px; padding-block: 14px; color: var(--ink-3); font-size: var(--fs-12); }
.foot-mark { letter-spacing: .09em; }
@media (max-width: 760px) {
  /* 紧凑两行：品牌+用户/退出/主题一行，导航一行。用户芯片只留头像，
     长用户名不再把工具区挤到第二行（全名在 title/aria-label）。 */
  .public-width { padding-inline: 12px; }
  .top-inner { flex-wrap: wrap; min-height: 0; padding-block: 6px 8px; gap: 6px 8px; }
  .top-inner :deep(.brand-mark) { gap: 7px; min-height: 40px; }
  .top-inner :deep(.brand-mark .mark) { width: 32px; height: 32px; }
  .top-inner :deep(.brand-mark strong) { font-size: 1rem; }
  .top-inner :deep(.brand-mark small) { display: none; }
  .main-nav { order: 3; flex: 1 0 100%; justify-content: stretch; padding: 3px; }
  .main-nav .top-link { flex: 1 1 0; min-height: 36px; padding-inline: 6px; }
  .top-tools { margin-left: auto; gap: 4px; flex: none; }
  .viewer-chip { min-height: 40px; padding: 2px; }
  .viewer { display: none; }
  .avatar { width: 34px; height: 34px; }
  .logout-btn, .register-btn { padding-inline: 9px; }
  .login-link { min-height: 40px; padding-inline: 9px; }
  .foot-inner { flex-direction: column; align-items: flex-start; }
}
</style>

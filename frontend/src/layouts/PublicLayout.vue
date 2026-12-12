<template>
  <div class="public-shell">
    <a class="skip" href="#public-content" @click.prevent="content?.focus()">跳到内容</a>
    <header class="public-top">
      <div class="public-width top-inner">
        <BrandMark />
        <nav aria-label="前台导航">
          <RouterLink to="/" class="top-link" exact-active-class="current">号码目录</RouterLink>
          <ThemeSwitch variant="toggle" />
          <RouterLink to="/admin" class="btn btn-outline btn-sm admin-link">
            <Icon name="lock" :size="14" /><span>管理后台</span>
          </RouterLink>
        </nav>
      </div>
    </header>

    <main id="public-content" ref="content" tabindex="-1" class="public-width public-content">
      <RouterView v-slot="{ Component }"><component :is="Component" :key="route.path" /></RouterView>
    </main>

    <footer class="public-footer">
      <div class="public-width foot-inner">
        <span class="foot-mark mono">KAOQYSMS / SIGNAL DESK</span>
        <span>仅展示管理员主动公开的号码与短信。</span>
      </div>
    </footer>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { RouterLink, RouterView, useRoute } from 'vue-router'
import BrandMark from '@/components/BrandMark.vue'
import Icon from '@/components/Icon.vue'
import ThemeSwitch from '@/components/ThemeSwitch.vue'

const content = ref<HTMLElement | null>(null)
const route = useRoute()
</script>

<style scoped>
.public-shell { display: flex; flex-direction: column; min-height: 100vh; min-height: 100dvh; }
.public-width { width: min(100%, var(--maxw)); margin-inline: auto; padding-inline: clamp(15px, 4vw, 42px); }
.public-top { border-bottom: 1px solid var(--line); background: var(--surface); }
.top-inner { display: flex; gap: 12px; justify-content: space-between; align-items: center; min-height: var(--header-h); }
nav { display: flex; align-items: center; gap: 10px; }
.top-link { align-content: center; min-height: 44px; padding: 0 12px; border-bottom: 2px solid transparent; color: var(--ink-2); font-size: var(--fs-13); }
.top-link:hover, .top-link.current { color: var(--acc); }
.top-link.current { border-bottom-color: var(--acc); font-weight: 650; }
.public-content { flex: 1; padding-block: clamp(22px, 4.1vw, 52px) clamp(42px, 6vw, 75px); }
.public-footer { border-top: 1px solid var(--line); }
.foot-inner { min-height: 66px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 5px 12px; padding-block: 14px; color: var(--ink-3); font-size: var(--fs-12); }
.foot-mark { letter-spacing: .09em; }
@media (max-width: 570px) {
  .top-inner { min-height: 62px; }
  .top-link { display: none; }
  nav { gap: 6px; }
  .admin-link { gap: 5px; }
  .foot-inner { flex-direction: column; align-items: flex-start; }
}
</style>

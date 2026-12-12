<template>
  <div class="pub">
    <header class="head">
      <div class="inner head-inner">
        <BrandMark sub="公开接码" />
        <nav class="nav" aria-label="主导航">
          <RouterLink to="/" class="nav-link" active-class="on">号码墙</RouterLink>
          <ThemeSwitch variant="toggle" />
          <RouterLink to="/admin/login" class="btn btn-outline btn-sm enter">管理入口</RouterLink>
        </nav>
      </div>
    </header>

    <main class="inner main">
      <RouterView />
    </main>

    <footer class="foot">
      <div class="inner foot-inner">
        <span>仅展示管理员公开的号码与短信</span>
        <span class="sep" aria-hidden="true">·</span>
        <span class="faint">短信内容来自上游，刷新即可获取最新</span>
      </div>
    </footer>
  </div>
</template>

<script setup lang="ts">
import { RouterView } from 'vue-router'
import BrandMark from '@/components/BrandMark.vue'
import ThemeSwitch from '@/components/ThemeSwitch.vue'
</script>

<style scoped>
.pub {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

.inner {
  width: 100%;
  max-width: var(--maxw);
  margin: 0 auto;
  padding: 0 clamp(16px, 4vw, 32px);
}

.head {
  position: sticky;
  top: 0;
  z-index: var(--z-header);
  border-bottom: 1px solid var(--line);
  background: var(--veil);
  backdrop-filter: blur(var(--blur-lg)) saturate(150%);
  -webkit-backdrop-filter: blur(var(--blur-lg)) saturate(150%);
}

.head-inner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-4);
  height: var(--header-h);
}

.nav {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
}

.nav-link {
  padding: 6px 10px;
  border-radius: var(--r-sm);
  font-size: var(--fs-13);
  color: var(--ink-2);
  transition:
    color var(--t),
    background var(--t);
}

.nav-link:hover {
  color: var(--ink-1);
  background: var(--glass-bg-2);
}

.nav-link.on {
  color: var(--ink-1);
  background: var(--acc-soft);
}

.main {
  flex: 1;
  padding-top: clamp(20px, 3vw, 32px);
  padding-bottom: var(--sp-8);
}

.foot {
  border-top: 1px solid var(--line);
}

.foot-inner {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: center;
  gap: var(--sp-2);
  padding-top: 18px;
  padding-bottom: 22px;
  font-size: var(--fs-11);
  color: var(--ink-2);
}

.sep {
  color: var(--ink-3);
}

@media (max-width: 560px) {
  .enter {
    display: none;
  }
}
</style>

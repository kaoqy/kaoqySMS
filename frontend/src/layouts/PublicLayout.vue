<template>
  <div class="pub">
    <header class="head">
      <div class="inner head-inner">
        <BrandMark sub="公开接码" />
        <nav class="nav" aria-label="主导航">
          <RouterLink to="/" class="nav-link">号码墙</RouterLink>
          <a class="btn btn-outline btn-sm" href="/admin/login">管理入口</a>
        </nav>
      </div>
    </header>

    <main class="inner main">
      <RouterView />
    </main>

    <footer class="foot">
      <div class="inner foot-inner">
        <span>仅展示管理员公开的号码与短信</span>
        <span class="faint">·</span>
        <span class="faint">短信内容来自上游，刷新即可获取最新</span>
      </div>
    </footer>
  </div>
</template>

<script setup lang="ts">
import { RouterView } from 'vue-router'
import BrandMark from '@/components/BrandMark.vue'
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
  z-index: 30;
  border-bottom: 1px solid var(--line);
  background: var(--head-bg);
  backdrop-filter: blur(16px) saturate(150%);
  -webkit-backdrop-filter: blur(16px) saturate(150%);
}

.head-inner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  height: 60px;
}

.nav {
  display: flex;
  align-items: center;
  gap: 8px;
}

.nav-link {
  padding: 6px 10px;
  border-radius: var(--r-sm);
  font-size: 13px;
  color: var(--text-dim);
  transition: color var(--t), background var(--t);
}

.nav-link:hover {
  color: var(--text);
  background: var(--panel-2);
}

.main {
  flex: 1;
  padding-top: clamp(20px, 3vw, 34px);
  padding-bottom: 48px;
}

.foot {
  border-top: 1px solid var(--line);
}

.foot-inner {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding-top: 18px;
  padding-bottom: 22px;
  font-size: 11.5px;
  color: var(--text-dim);
}
</style>

<template>
  <div class="page">
    <header class="spread header">
      <div>
        <div class="title">kaoqySMS</div>
        <div class="muted sub">接码面板 · 免登录查看</div>
      </div>
      <n-button size="small" quaternary tag="a" href="/admin/login">管理入口</n-button>
    </header>
    <router-view />
    <footer class="muted footer">仅展示管理员公开的号码与短信</footer>
  </div>
</template>

<script setup lang="ts">
import { NButton } from 'naive-ui'
</script>

<style scoped>
.header { padding: 8px 0 18px; }
.title { font-size: 20px; font-weight: 700; letter-spacing: 0.4px; }
.sub { font-size: 12px; }
.footer { text-align: center; font-size: 12px; padding: 28px 0 12px; }
</style>

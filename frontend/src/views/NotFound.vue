<template>
  <section class="missing" aria-labelledby="missing-title">
    <div class="missing-index mono" aria-hidden="true">404<span> / LOST SIGNAL</span></div>
    <div class="missing-body">
      <p class="eyebrow accent">PAGE NOT FOUND</p>
      <h1 id="missing-title" class="display-type">页面未找到</h1>
      <p class="faint">这个链接可能已失效，也可能输入有误。你可以回到号码目录，继续查看公开短信。</p>
      <RouterLink class="btn btn-primary" to="/"><Icon name="arrowLeft" :size="17" />返回号码目录</RouterLink>
    </div>
  </section>
</template>

<script setup lang="ts">
import { RouterLink } from 'vue-router'
import Icon from '@/components/Icon.vue'
</script>

<style scoped>
.missing { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.6fr); min-height: 260px; border-block: 1px solid var(--line); }
.missing-index { display: flex; flex-direction: column; justify-content: center; padding: clamp(16px, 4vw, 42px); background: var(--desk); color: var(--desk-signal); font-size: clamp(2.5rem, 11vw, 6rem); line-height: 1; }
.missing-index span { font-size: var(--fs-12); color: var(--desk-dim); letter-spacing: .1em; margin-top: 12px; }
.missing-body { display: grid; justify-items: start; align-content: center; gap: 12px; padding: clamp(16px, 4vw, 45px); }
.missing-body h1 { font-size: clamp(2rem, 5vw, 3.4rem); }
.missing-body .btn { margin-top: 6px; }
@media (max-width: 590px) { .missing { grid-template-columns: minmax(0, 1fr); } .missing-body { padding-inline: 0; } }
</style>

<template>
  <div class="auth-frame">
    <aside class="auth-art" aria-hidden="true">
      <div>
        <SignalArtwork />
        <p class="caption">自托管的个人号码与短信收件箱。</p>
      </div>
    </aside>
    <div class="auth-content">
      <header class="auth-bar"><BrandMark /><ThemeSwitch variant="toggle" /></header>
      <main class="auth-main"><slot /></main>
      <footer class="auth-footer"><slot name="footer" /></footer>
    </div>
  </div>
</template>

<script setup lang="ts">
import BrandMark from './BrandMark.vue'
import SignalArtwork from './SignalArtwork.vue'
import ThemeSwitch from './ThemeSwitch.vue'
</script>

<style scoped>
.auth-frame { min-height: 100vh; min-height: 100dvh; display: grid; grid-template-columns: minmax(240px, .62fr) minmax(0, 1fr); }
.auth-art {
  color: var(--desk-ink); padding: clamp(24px, 4.5vw, 65px); display: grid; align-content: center; gap: 16px;
  background:
    radial-gradient(520px 320px at 110% -10%, var(--desk-soft), transparent 62%),
    radial-gradient(var(--desk-line) 1px, transparent 1px) 0 0 / 22px 22px,
    var(--desk);
}
.auth-art > div > svg { max-width: 300px; height: auto; margin-inline: -7px 0; }
.caption { color: var(--desk-dim); margin-top: 12px; }
.auth-content { display: flex; flex-direction: column; min-width: 0; padding-inline: clamp(16px, 5vw, 68px); }
.auth-bar, .auth-footer { display: flex; align-items: center; gap: 10px; justify-content: space-between; min-height: 56px; }
.auth-bar { border-bottom: 1px solid var(--line); }
.auth-main { flex: 1; display: grid; align-content: center; justify-items: center; padding-block: clamp(24px, 4vw, 54px); }
.auth-footer { border-top: 1px solid var(--line); color: var(--ink-3); font: var(--fs-11)/1.4 var(--font-mono); letter-spacing: .06em; flex-wrap: wrap; min-height: 58px; padding-block: 13px; }
@media (max-width: 800px) {
  .auth-frame { grid-template-columns: minmax(0, 1fr); grid-template-rows: auto minmax(0, 1fr); }
  .auth-art { display: none; }
    .auth-art > div { display: flex; align-items: center; gap: 14px; }
  .auth-art > div > svg { width: 92px; flex: none; margin: 0; }
    .auth-bar { min-height: 63px; }
}
</style>

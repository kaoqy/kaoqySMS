<template>
  <n-config-provider :theme="naiveTheme" :theme-overrides="overrides" abstract>
    <n-message-provider placement="top-right" :max="3" :duration="3200">
      <n-dialog-provider>
        <div class="route-progress" :class="{ active: navigating }" aria-hidden="true"><span /></div>
        <router-view />
      </n-dialog-provider>
    </n-message-provider>
  </n-config-provider>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  NConfigProvider,
  NDialogProvider,
  NMessageProvider,
  darkTheme,
  type GlobalThemeOverrides,
} from 'naive-ui'
import { naivePalette, useTheme } from './theme'

const { mode, accent } = useTheme()
const router = useRouter()
const navigating = ref(false)
let progressTimer: number | undefined
let progressDone: number | undefined
const stopStart = router.beforeEach(() => {
  window.clearTimeout(progressDone)
  navigating.value = true
})
const stopEnd = router.afterEach(() => {
  window.clearTimeout(progressDone)
  progressDone = window.setTimeout(() => { navigating.value = false }, 180)
})
onBeforeUnmount(() => {
  stopStart()
  stopEnd()
  window.clearTimeout(progressTimer)
  window.clearTimeout(progressDone)
})

const FONT = 'system-ui, -apple-system, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif'

const naiveTheme = computed(() => (mode.value === 'dark' ? darkTheme : null))

const overrides = computed<GlobalThemeOverrides>(() => {
  const p = naivePalette(mode.value, accent.value)
  const dark = mode.value === 'dark'
  return {
    common: {
      primaryColor: p.primary,
      primaryColorHover: p.primaryHover,
      primaryColorPressed: p.primaryPressed,
      primaryColorSuppl: p.primarySuppl,
      borderRadius: '8px',
      borderRadiusSmall: '6px',
      fontFamily: FONT,
      textColorBase: dark ? '#f3f2e9' : '#202923',
      textColor2: dark ? '#d5dfd3' : '#414f45',
      textColor3: dark ? '#b3c2b5' : '#5b675d',
      bodyColor: dark ? '#1a221e' : '#f6f4ee',
      cardColor: dark ? '#232f28' : '#fffefa',
      modalColor: dark ? '#232f28' : '#fffefa',
      popoverColor: dark ? '#2a382e' : '#fffefa',
      dividerColor: dark ? '#3d4b41' : '#dedfd5',
      borderColor: dark ? '#66786a' : '#afb7aa',
      errorColor: dark ? '#ffaaa0' : '#a22f32',
      successColor: dark ? '#a3d9ac' : '#235b41',
      warningColor: dark ? '#ffc890' : '#884408',
      infoColor: dark ? '#a4d1e4' : '#2a5773',
    },
  }
})
</script>

<style>
.route-progress {
  position: fixed; inset: 0 0 auto; z-index: 3000; height: 3px; pointer-events: none;
  opacity: 0; transition: opacity .18s ease;
}
.route-progress.active { opacity: 1; }
.route-progress span {
  display: block; height: 100%; width: 38%; border-radius: 0 2px 2px 0;
  background: linear-gradient(90deg, var(--acc), var(--acc-soft));
  animation: route-slide 1.05s ease-in-out infinite;
}
@keyframes route-slide { 0% { transform: translateX(-110%); } 100% { transform: translateX(300%); } }
</style>

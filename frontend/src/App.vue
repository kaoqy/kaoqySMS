<template>
  <n-config-provider :theme="theme" :theme-overrides="overrides">
    <n-message-provider placement="top-right" :max="3">
      <n-dialog-provider>
        <router-view />
      </n-dialog-provider>
    </n-message-provider>
  </n-config-provider>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import {
  NConfigProvider,
  NDialogProvider,
  NMessageProvider,
  darkTheme,
  type GlobalThemeOverrides,
} from 'naive-ui'

const FONT =
  'ui-sans-serif, -apple-system, BlinkMacSystemFont, "Segoe UI", "Inter", "PingFang SC", "Microsoft YaHei", sans-serif'

const dark = ref(false)
let mq: MediaQueryList | null = null
let handler: ((e: MediaQueryListEvent) => void) | null = null

onMounted(() => {
  mq = window.matchMedia('(prefers-color-scheme: dark)')
  dark.value = mq.matches
  handler = (e: MediaQueryListEvent) => {
    dark.value = e.matches
  }
  mq.addEventListener('change', handler)
})

onUnmounted(() => {
  if (mq && handler) mq.removeEventListener('change', handler)
})

const theme = computed(() => (dark.value ? darkTheme : null))

const overrides = computed<GlobalThemeOverrides>(() => ({
  common: {
    primaryColor: '#6366f1',
    primaryColorHover: '#818cf8',
    primaryColorPressed: '#4f46e5',
    primaryColorSuppl: '#06b6d4',
    borderRadius: '10px',
    borderRadiusSmall: '8px',
    fontFamily: FONT,
    textColorBase: dark.value ? '#eef1f7' : '#0e1424',
    bodyColor: 'transparent',
    cardColor: dark.value ? '#10131f' : '#ffffff',
    modalColor: dark.value ? '#10131f' : '#ffffff',
    popoverColor: dark.value ? '#141827' : '#ffffff',
  },
}))
</script>

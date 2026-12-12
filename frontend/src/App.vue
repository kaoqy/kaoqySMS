<template>
  <n-config-provider :theme="naiveTheme" :theme-overrides="overrides" abstract>
    <n-message-provider placement="top-right" :max="3" :duration="3200">
      <n-dialog-provider>
        <router-view />
      </n-dialog-provider>
    </n-message-provider>
  </n-config-provider>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import {
  NConfigProvider,
  NDialogProvider,
  NMessageProvider,
  darkTheme,
  type GlobalThemeOverrides,
} from 'naive-ui'
import { naivePalette, useTheme } from './theme'

const { mode, accent } = useTheme()

const FONT =
  'ui-sans-serif, -apple-system, BlinkMacSystemFont, "Segoe UI", "Inter", "PingFang SC", "Microsoft YaHei", sans-serif'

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
      borderRadius: '12px',
      borderRadiusSmall: '9px',
      fontFamily: FONT,
      textColorBase: dark ? '#e8eef7' : '#0a1220',
      textColor2: dark ? '#9dafc4' : '#3d4b60',
      textColor3: dark ? '#74849a' : '#56637a',
      bodyColor: 'transparent',
      cardColor: dark ? '#0b0e17' : '#ffffff',
      modalColor: dark ? '#0b0e17' : '#ffffff',
      popoverColor: dark ? '#10141f' : '#ffffff',
      dividerColor: dark ? 'rgba(150,180,220,0.12)' : 'rgba(16,32,56,0.12)',
      borderColor: dark ? 'rgba(150,180,220,0.16)' : 'rgba(16,32,56,0.16)',
      errorColor: dark ? '#ff7591' : '#b3173f',
      successColor: dark ? '#34d9a4' : '#0b7a58',
      warningColor: dark ? '#f5b544' : '#9a5b00',
      infoColor: dark ? '#56c8f5' : '#0b5f8a',
    },
  }
})
</script>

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

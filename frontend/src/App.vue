<template>
  <n-config-provider :theme="theme" :theme-overrides="overrides">
    <n-message-provider>
      <n-dialog-provider>
        <router-view />
      </n-dialog-provider>
    </n-message-provider>
  </n-config-provider>
</template>

<script setup lang="ts">
import { computed, ref, onMounted, onUnmounted } from 'vue'
import { NConfigProvider, NDialogProvider, NMessageProvider, darkTheme } from 'naive-ui'

const mq = ref<MediaQueryList | null>(null)
const dark = ref(false)

onMounted(() => {
  mq.value = window.matchMedia('(prefers-color-scheme: dark)')
  dark.value = mq.value.matches
  const handler = (e: MediaQueryListEvent) => { dark.value = e.matches }
  mq.value.addEventListener('change', handler)
  onUnmounted(() => mq.value?.removeEventListener('change', handler))
})

const theme = computed(() => (dark.value ? darkTheme : null))
const overrides = {
  common: { primaryColor: '#2563eb', primaryColorHover: '#3b82f6', borderRadius: '10px' },
}
</script>

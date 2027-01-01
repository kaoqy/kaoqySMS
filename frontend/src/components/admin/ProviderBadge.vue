<template>
  <span class="pill brand provider-badge" :title="`上游插件 ${providerId}`">{{ label }}</span>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { providerIdOf } from '@/utils/providers'

const props = defineProps<{
  provider?: string | null
  /** 插件展示名（调用方从插件清单解析）；缺失时显示插件 id。 */
  name?: string
}>()
const providerId = computed(() => providerIdOf(props))
const label = computed(() => props.name?.trim() || providerId.value)
</script>

<style scoped>
.provider-badge { flex: none; }
</style>

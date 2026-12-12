<template>
  <span class="pill" :class="meta.tone">
    <span class="dot" />
    {{ meta.label }}
  </span>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { statusMeta } from '@/utils/labels'

const props = defineProps<{ status: string }>()
const meta = computed(() => statusMeta(props.status))
</script>

<template>
  <DeskFilters :model-value="modelValue" :options="options" :label="label"
    @update:model-value="emit('update:modelValue', $event)" />
</template>

<script setup lang="ts">
import { computed } from 'vue'
import DeskFilters from './DeskFilters.vue'
import type { Provider } from '@/api/types'
import { providerFilterOptions } from '@/utils/providers'

const props = withDefaults(defineProps<{
  modelValue: string
  providers: readonly Provider[]
  label?: string
}>(), { label: '按上游插件筛选' })
const emit = defineEmits<{ 'update:modelValue': [value: string] }>()
const options = computed(() => providerFilterOptions(props.providers, props.modelValue))
</script>

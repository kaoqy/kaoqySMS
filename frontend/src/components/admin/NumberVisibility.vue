<template>
  <div class="visibility">
    <AppSwitch
      :model-value="modelValue"
      :aria-label="`公开号码 ${phone} 的短信`"
      :disabled="disabled || (!available && !modelValue)"
      @update:model-value="requestChange"
    />
    <span>{{ !available ? (modelValue ? '当前不可见' : '不可公开') : modelValue ? '已公开' : '未公开' }}</span>
  </div>
</template>

<script setup lang="ts">
import { useDialog } from '@/feedback'
import AppSwitch from '@/components/AppSwitch.vue'

const props = withDefaults(defineProps<{
  modelValue: boolean
  phone: string
  disabled?: boolean
  available?: boolean
}>(), { available: true })

const emit = defineEmits<{ 'update:modelValue': [value: boolean] }>()
const dialog = useDialog()

function requestChange(value: boolean) {
  if (props.disabled) return
  if (!value) {
    emit('update:modelValue', false)
    return
  }
  if (!props.available) return
  dialog.warning({
    title: '公开号码及短信？',
    content: `${props.phone} 将出现在公开号码目录，访客可以查看此号码的短信。请确认这些短信可以公开。`,
    positiveText: '确认公开',
    negativeText: '保持私有',
    onPositiveClick: () => {
      if (!props.disabled) emit('update:modelValue', true)
    },
  })
}
</script>

<style scoped>
.visibility {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: var(--touch);
  color: var(--ink-2);
  font-size: var(--fs-13, 13px);
}
</style>

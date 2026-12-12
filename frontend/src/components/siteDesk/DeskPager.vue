<template>
  <nav class="desk-pager sd-pager" :aria-label="label" :aria-busy="busy || undefined">
    <p class="desk-pager-count mono" role="status">共 {{ formatInt(total) }} 项 · 第 {{ page }} / {{ last }} 页</p>
    <div v-if="last > 1" class="desk-pager-actions">
      <button type="button" class="btn btn-outline btn-sm" :aria-disabled="busy || page <= 1" @click="move(-1)">
        <Icon name="arrowLeft" :size="14" />上一页
      </button>
      <button type="button" class="btn btn-outline btn-sm" :aria-disabled="busy || page >= last" @click="move(1)">
        下一页<Icon name="arrowRight" :size="14" />
      </button>
    </div>
  </nav>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import Icon from '@/components/Icon.vue'
import { formatInt } from '@/utils/format'

const props = defineProps<{ label: string; total: number; page: number; size: number; busy: boolean }>()
const emit = defineEmits<{ change: [page: number] }>()
const last = computed(() => Math.max(1, Math.ceil(props.total / Math.max(1, props.size))))

function move(delta: number) {
  const page = props.page + delta
  if (!props.busy && page >= 1 && page <= last.value) emit('change', page)
}
</script>

<style scoped>
.desk-pager { display: flex; min-width: 0; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px 16px; }
.desk-pager-count { color: var(--ink-3); font-size: var(--fs-12); overflow-wrap: anywhere; }
.desk-pager-actions { display: flex; flex-wrap: wrap; gap: 8px; }
</style>

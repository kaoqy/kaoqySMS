<template>
  <n-tag :type="tagType" size="small" round>{{ text }}</n-tag>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { NTag } from 'naive-ui'

const props = defineProps<{ status: string; kind?: 'number' | 'account' | 'order' }>()

const MAP: Record<string, { text: string; type: 'default' | 'success' | 'warning' | 'error' | 'info' }> = {
  active: { text: '生效中', type: 'success' },
  unpaid: { text: '待支付', type: 'warning' },
  paid: { text: '已支付', type: 'success' },
  selected: { text: '已选', type: 'info' },
  expired: { text: '已过期', type: 'default' },
  released: { text: '已释放', type: 'default' },
  refunded: { text: '已退款', type: 'info' },
  need_relogin: { text: '需重登', type: 'warning' },
  banned: { text: '已封禁', type: 'error' },
  disabled: { text: '已禁用', type: 'default' },
  pending: { text: '处理中', type: 'warning' },
  failed: { text: '失败', type: 'error' },
  cancelled: { text: '已取消', type: 'default' },
  created: { text: '已创建', type: 'info' },
  logged_in: { text: '已登录', type: 'success' },
}

const text = computed(() => MAP[props.status]?.text ?? props.status)
const tagType = computed(() => MAP[props.status]?.type ?? 'default')
</script>

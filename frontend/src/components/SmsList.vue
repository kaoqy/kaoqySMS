<template>
  <div v-if="items.length === 0" class="empty">
    {{ emptyText }}
  </div>
  <div v-else class="sms-list">
    <div v-for="item in items" :key="item.id" class="sms-item">
      <div class="spread">
        <span class="mono sender">{{ item.sender || '未知发送方' }}</span>
        <span class="muted time">{{ item.send_time || '' }}</span>
      </div>
      <div class="content">{{ item.content }}</div>
      <div v-if="item.code" class="row">
        <span class="chip" @click="copyCode(item.code)">验证码 {{ item.code }} · 点击复制</span>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import type { PublicSms } from '@/api/types'

withDefaults(defineProps<{ items: PublicSms[]; emptyText?: string }>(), {
  emptyText: '还没有收到短信',
})

function copyCode(code: string | null) {
  if (!code) return
  void navigator.clipboard?.writeText(code)
}
</script>

<style scoped>
.sms-list { display: flex; flex-direction: column; gap: 10px; }
.sms-item {
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 12px;
}
.sender { font-size: 13px; color: var(--muted); }
.time { font-size: 12px; }
.content { margin-top: 6px; white-space: pre-wrap; word-break: break-word; line-height: 1.55; }
.empty {
  text-align: center;
  padding: 32px 16px;
  color: var(--muted);
  border: 1px dashed var(--line);
  border-radius: 12px;
}
</style>

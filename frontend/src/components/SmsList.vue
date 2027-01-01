<template>
  <div v-if="loading" class="sms-loading" role="status" aria-busy="true"><span class="spin" aria-hidden="true" />正在读取短信…</div>
  <EmptyState v-else-if="items.length === 0" icon="inbox" :title="emptyTitle" :hint="emptyHint" />
  <div v-else class="sms-records">
    <ul role="list">
      <li v-for="item in items" :key="item.id" class="message-row">
        <span class="sender-mark" aria-hidden="true"><Icon name="message" :size="17" /></span>
        <article>
          <header class="message-head">
            <h3>{{ item.sender || '未知发送方' }}</h3>
            <time v-if="item.send_time" :title="item.send_time" :datetime="item.send_time">{{ dateTime(item.send_time, 'upstream') }}</time>
            <span v-else class="faint">时间未知</span>
          </header>
          <p class="message-text">{{ item.content }}</p>
          <footer class="message-actions">
            <button v-if="item.code" type="button" class="btn btn-sm code" :aria-label="`复制验证码 ${item.code}`"
              @click="copy(item.code, item.id, 'code')">
              <Icon :name="copied === `${item.id}:code` ? 'check' : 'key'" :size="14" />
              <span class="mono">{{ item.code }}</span><span>{{ copied === `${item.id}:code` ? '已复制' : '验证码' }}</span>
            </button>
            <button type="button" class="btn btn-ghost btn-sm" @click="copy(item.content, item.id, 'content')">
              <Icon :name="copied === `${item.id}:content` ? 'check' : 'copy'" :size="14" />
              {{ copied === `${item.id}:content` ? '已复制全文' : '复制全文' }}
            </button>
          </footer>
        </article>
      </li>
    </ul>
    <p v-if="copyError" class="notice warn" role="status">复制失败，请选中文本后手动复制。</p>
    <span class="sr-only" aria-live="polite">{{ copied ? '已复制到剪贴板' : '' }}</span>
  </div>
</template>

<script setup lang="ts">
import { onUnmounted, ref } from 'vue'
import EmptyState from './EmptyState.vue'
import Icon from './Icon.vue'
import type { PublicSms } from '@/api/types'
import { copyText } from '@/utils/clipboard'
import { dateTime } from '@/utils/time'

withDefaults(defineProps<{ items: PublicSms[]; loading?: boolean; emptyTitle?: string; emptyHint?: string }>(), {
  loading: false,
  emptyTitle: '还没有短信',
  emptyHint: '暂未收到短信，可以刷新查看最新记录。',
})
const copied = ref('')
const copyError = ref(false)
let timer: number | undefined
let mounted = true
async function copy(value: string, id: number, part: 'code' | 'content') {
  const ok = await copyText(value)
  if (!mounted) return
  window.clearTimeout(timer)
  copyError.value = !ok
  copied.value = ok ? `${id}:${part}` : ''
  if (ok) timer = window.setTimeout(() => { copied.value = '' }, 1800)
}
onUnmounted(() => { mounted = false; window.clearTimeout(timer) })
</script>

<style scoped>
.sms-records { min-width: 0; border: 1px solid var(--line); border-radius: var(--r-lg); background: var(--surface); }
.message-row { content-visibility: auto; contain-intrinsic-size: auto 120px; display: grid; grid-template-columns: auto minmax(0, 1fr); align-items: start; gap: 12px; padding: clamp(11px, 2.2vw, 20px); }
.message-row + .message-row { border-top: 1px solid var(--line); }
.sender-mark { width: 34px; height: 34px; display: grid; place-items: center; border-radius: var(--r-sm); background: var(--acc-soft); color: var(--acc); }
.message-head, .message-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 5px 10px; }
.message-head { justify-content: space-between; }
.message-head h3 { font-size: var(--fs-13); overflow-wrap: anywhere; }
.message-head time, .message-head .faint { color: var(--ink-3); font: var(--fs-11)/1.4 var(--font-mono); }
.message-text { margin-top: 6px; line-height: 1.68; white-space: pre-wrap; overflow-wrap: anywhere; }
.message-actions { margin: 7px 0 -3px; }
.code { border: 1px solid var(--acc-line); background: var(--acc-soft); color: var(--acc); }
.code:hover { border-color: var(--acc); }
.code .mono { font-size: var(--fs-14); letter-spacing: .05em; }
.sms-loading { padding: 18px 0; display: flex; align-items: center; gap: 10px; color: var(--ink-3); }
.notice { margin: 8px 12px 12px; }
@media (max-width: 430px) { .message-row { gap: 9px; } .sender-mark { width: 29px; height: 29px; } }
</style>

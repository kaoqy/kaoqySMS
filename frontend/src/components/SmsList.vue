<template>
  <div v-if="loading" class="sms-loading" role="status" aria-busy="true"><span class="spin" aria-hidden="true" />正在读取短信…</div>
  <EmptyState v-else-if="items.length === 0" icon="inbox" :title="emptyTitle" :hint="emptyHint" />
  <div v-else class="sms-records">
    <div v-if="items.length > 3" class="sms-filter">
      <label class="sms-filter-field">
        <Icon name="search" :size="15" aria-hidden="true" />
        <span class="sr-only">筛选短信</span>
        <input v-model="query" type="search" placeholder="筛选发送方、正文或验证码" autocomplete="off" />
      </label>
      <span class="sms-filter-count mono" role="status">{{ visible.length }} / {{ items.length }}</span>
    </div>
    <EmptyState v-if="visible.length === 0" icon="search" title="没有匹配的短信" hint="换个关键词，或清空筛选查看全部。">
      <template #action><button type="button" class="btn btn-outline btn-sm" @click="query = ''">清空筛选</button></template>
    </EmptyState>
    <ul v-else role="list">
      <li v-for="(item, index) in visible" :key="item.id" class="message-row" :class="{ latest: index === 0 && !query }">
        <span class="sender-mark" aria-hidden="true"><Icon name="message" :size="17" /></span>
        <article>
          <header class="message-head">
            <h3>{{ item.direction === 'outbound' ? `发送至 ${item.receiver || '未知收件方'}` : (item.sender || '未知发送方') }}<span v-if="item.direction === 'outbound'" class="direction-badge">已发送</span><span v-else-if="showDirection" class="direction-badge inbound">已接收</span><span v-if="index === 0 && !query" class="latest-badge">最新</span></h3>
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
import { computed, onUnmounted, ref } from 'vue'
import EmptyState from './EmptyState.vue'
import Icon from './Icon.vue'
import type { PublicSms } from '@/api/types'
import { copyText } from '@/utils/clipboard'
import { dateTime } from '@/utils/time'
import { filterSms } from '@/utils/smsFilter'

const props = withDefaults(defineProps<{ items: PublicSms[]; loading?: boolean; emptyTitle?: string; emptyHint?: string; showDirection?: boolean }>(), {
  loading: false,
  showDirection: false,
  emptyTitle: '还没有短信',
  emptyHint: '暂未收到短信，可以刷新查看最新记录。',
})
const query = ref('')
const visible = computed(() => filterSms(props.items, query.value))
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
.sms-records { display: grid; gap: 10px; min-width: 0; }
.sms-records > ul { border: 1px solid var(--line); border-radius: var(--r-lg); background: var(--surface); box-shadow: var(--sh-1); overflow: hidden; }
.sms-filter { display: flex; align-items: center; gap: 9px; }
.sms-filter-field {
  display: flex; align-items: center; gap: 8px; flex: 1 1 auto; min-width: 0; min-height: var(--touch);
  padding-inline: 12px; border: 1px solid var(--control-line); border-radius: var(--r-full); background: var(--surface);
  color: var(--ink-3); transition: border-color var(--t), box-shadow var(--t);
}
.sms-filter-field:focus-within { border-color: var(--acc); box-shadow: var(--sh-focus); color: var(--acc); }
.sms-filter-field input { flex: 1 1 auto; min-width: 0; border: 0; outline: 0; background: transparent; color: var(--ink-1); font-size: var(--fs-13); }
.sms-filter-count { color: var(--ink-3); font-size: var(--fs-11); flex: none; }
.direction-badge {
  margin-left: 7px; padding: 1px 7px; border-radius: var(--r-full); vertical-align: 1px;
  color: var(--acc); background: var(--acc-soft); font-size: var(--fs-10); font-weight: 700;
}
.direction-badge.inbound { color: var(--ink-2); background: var(--muted-surface); }
.latest-badge {
  margin-left: 7px; padding: 1px 7px; border-radius: var(--r-full); vertical-align: 1px;
  color: var(--on-acc); background: var(--acc); font-size: var(--fs-10); font-weight: 750; letter-spacing: .04em;
}
.message-row.latest { background: linear-gradient(90deg, var(--acc-soft-2), transparent 55%); box-shadow: inset 3px 0 0 var(--acc); }
.message-row { content-visibility: auto; contain-intrinsic-size: auto 120px; display: grid; grid-template-columns: auto minmax(0, 1fr); align-items: start; gap: 12px; padding: clamp(11px, 2.2vw, 20px); }
.message-row + .message-row { border-top: 1px solid var(--line); }
.sender-mark { width: 36px; height: 36px; display: grid; place-items: center; border-radius: 11px; background: linear-gradient(145deg, var(--acc-soft), var(--muted-surface)); color: var(--acc); border: 1px solid var(--acc-line); }
@media (hover: hover) { .message-row { transition: background var(--t); } .message-row:hover { background: var(--acc-soft-2); } }
.message-head, .message-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 5px 10px; }
.message-head { justify-content: space-between; }
.message-head h3 { font-size: var(--fs-13); overflow-wrap: anywhere; }
.message-head time, .message-head .faint { color: var(--ink-3); font: var(--fs-11)/1.4 var(--font-mono); }
.message-text { margin-top: 6px; line-height: 1.68; white-space: pre-wrap; overflow-wrap: anywhere; }
.message-actions { margin: 7px 0 -3px; }
.code { border: 1px solid var(--acc-line); background: var(--acc-soft); color: var(--acc); font-weight: 700; }
.code:active { transform: translateY(1px) scale(.98); }
.code:hover { border-color: var(--acc); }
.code .mono { font-size: var(--fs-14); letter-spacing: .05em; }
.sms-loading { padding: 18px 0; display: flex; align-items: center; gap: 10px; color: var(--ink-3); }
.notice { margin: 8px 12px 12px; }
@media (max-width: 430px) { .message-row { gap: 9px; } .sender-mark { width: 29px; height: 29px; } }
</style>

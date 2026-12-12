<template>
  <div v-if="loading" class="bubbles" aria-busy="true" aria-label="加载短信中">
    <div v-for="i in 3" :key="i" class="bubble">
      <div class="avatar sk" />
      <div class="body">
        <div class="sk" style="height: 12px; width: 120px" />
        <div class="sk" style="height: 38px; width: 100%; margin-top: 8px" />
      </div>
    </div>
  </div>

  <EmptyState
    v-else-if="items.length === 0"
    icon="message"
    :title="emptyTitle"
    :hint="emptyHint"
  />

  <div v-else class="bubbles">
    <article v-for="item in items" :key="item.id" class="bubble fade-up">
      <div class="avatar" aria-hidden="true">{{ initial(item.sender) }}</div>
      <div class="body">
        <header class="head">
          <span class="sender mono">{{ item.sender || '未知发送方' }}</span>
          <time class="time" :title="item.send_time || ''">{{ timeLabel(item.send_time) }}</time>
        </header>

        <p class="content">
          <template v-for="(seg, i) in segments(item.content)" :key="i">
            <button
              v-if="seg.code"
              type="button"
              class="code"
              :aria-label="`复制验证码 ${seg.text}`"
              @click="copyCode(seg.text, item.id)"
            >
              {{ seg.text }}
              <Icon :name="copiedId === item.id ? 'check' : 'copy'" :size="12" />
            </button>
            <span v-else>{{ seg.text }}</span>
          </template>
        </p>

        <footer class="foot">
          <span v-if="item.code" class="code-chip" :title="`接口识别验证码 ${item.code}`">
            <Icon name="key" :size="12" />
            {{ item.code }}
          </span>
          <button type="button" class="link-btn" @click="copyCode(item.content, item.id)">
            {{ copiedId === item.id ? '已复制全文' : '复制全文' }}
          </button>
        </footer>
      </div>
    </article>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import EmptyState from './EmptyState.vue'
import Icon from './Icon.vue'
import type { PublicSms } from '@/api/types'
import { copyText } from '@/utils/clipboard'
import { shortTime } from '@/utils/time'

withDefaults(
  defineProps<{
    items: PublicSms[]
    loading?: boolean
    emptyTitle?: string
    emptyHint?: string
  }>(),
  {
    loading: false,
    emptyTitle: '还没有收到短信',
    emptyHint: '号码已就绪，去目标服务发起验证，短信会自动出现在这里。',
  },
)

interface Segment {
  text: string
  code: boolean
}

const copiedId = ref<number | null>(null)
let timer: number | undefined

function initial(sender: string | null): string {
  const s = (sender ?? '').trim()
  if (!s) return '#'
  const first = s[0]
  return /[a-zA-Z]/.test(first) ? first.toUpperCase() : first
}

function timeLabel(iso: string | null): string {
  return iso ? shortTime(iso) : '时间未知'
}

/** 把 4-8 位连续数字切出来作为可点复制的验证码 */
function segments(content: string): Segment[] {
  const out: Segment[] = []
  const re = /\d+/g
  let last = 0
  let m: RegExpExecArray | null = re.exec(content)
  while (m !== null) {
    const digits = m[0]
    if (digits.length >= 4 && digits.length <= 8) {
      if (m.index > last) out.push({ text: content.slice(last, m.index), code: false })
      out.push({ text: digits, code: true })
      last = m.index + digits.length
    }
    m = re.exec(content)
  }
  if (last < content.length) out.push({ text: content.slice(last), code: false })
  return out.length > 0 ? out : [{ text: content, code: false }]
}

async function copyCode(text: string, id: number) {
  const ok = await copyText(text)
  if (!ok) return
  copiedId.value = id
  if (timer) window.clearTimeout(timer)
  timer = window.setTimeout(() => {
    copiedId.value = null
  }, 1400)
}
</script>

<style scoped>
.bubbles {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.bubble {
  display: flex;
  gap: 12px;
  align-items: flex-start;
}

.avatar {
  width: 34px;
  height: 34px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: 12px;
  background: var(--grad-soft);
  border: 1px solid var(--line);
  color: var(--brand);
  font-family: var(--font-mono);
  font-size: 13px;
  font-weight: 700;
  text-transform: uppercase;
}

.body {
  min-width: 0;
  max-width: min(680px, 100%);
  padding: 12px 14px;
  border-radius: 4px 14px 14px 14px;
  background: var(--panel);
  border: 1px solid var(--line);
  box-shadow: var(--shadow-1);
  flex: 1;
}

.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 6px;
}

.sender {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-dim);
  letter-spacing: 0.02em;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.time {
  font-size: 11px;
  color: var(--text-faint);
  flex: none;
}

.content {
  font-size: 13.5px;
  line-height: 1.7;
  color: var(--text);
  white-space: pre-wrap;
  word-break: break-word;
}

.code {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin: 0 2px;
  padding: 1px 8px;
  border-radius: 6px;
  border: 1px solid rgba(99, 102, 241, 0.35);
  background: var(--brand-soft);
  color: var(--brand);
  font-family: var(--font-mono);
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.08em;
  cursor: pointer;
  vertical-align: baseline;
  transition: background var(--t), color var(--t), border-color var(--t);
}

.code:hover {
  background: var(--brand);
  border-color: transparent;
  color: #fff;
}

.foot {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 8px;
}

.code-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--text-faint);
}

.link-btn {
  border: 0;
  background: transparent;
  padding: 0;
  font-size: 11.5px;
  color: var(--text-faint);
  cursor: pointer;
  transition: color var(--t);
}

.link-btn:hover {
  color: var(--brand);
}
</style>

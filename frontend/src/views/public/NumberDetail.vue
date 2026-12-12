<template>
  <div class="detail">
    <div class="topbar">
      <button type="button" class="btn btn-ghost btn-sm" @click="goBack">
        <Icon name="arrowLeft" :size="14" />
        返回号码墙
      </button>
    </div>

    <header class="head card">
      <div class="head-main">
        <div class="chips">
          <span class="chip mono cc">{{ country || '--' }}</span>
          <span v-if="label" class="chip">{{ label }}</span>
          <span v-if="smsCount !== null" class="chip">{{ smsCount }} 条短信</span>
          <span v-if="cached" class="chip">缓存</span>
        </div>
        <h1 class="mono">{{ phone }}</h1>
        <div class="head-sub">
          <span v-if="expireAt" class="meta">
            <Icon name="clock" :size="12" />
            到期 {{ shortTime(expireAt) }}
          </span>
          <span v-if="daysLeft !== null" class="meta">剩 {{ daysLeft }} 天</span>
          <span v-if="fetchedAt" class="meta faint">拉取于 {{ clockTime(fetchedAt) }}</span>
        </div>
      </div>

      <div class="head-actions">
        <CopyButton :text="phone" label="复制号码" variant="outline" />
        <RefreshButton :cooldown-seconds="5" :loading="loading" @refresh="load(true)" />
        <label class="auto">
          <AppSwitch v-model="auto" size="sm" ariaLabel="自动刷新短信" />
          <span>自动刷新</span>
        </label>
      </div>
    </header>

    <div v-if="notice" class="notice" :class="notice.tone" role="status">
      <Icon :name="notice.tone === 'bad' ? 'alert' : 'info'" :size="15" />
      <span>{{ notice.text }}</span>
    </div>

    <div class="list-head">
      <h2>
        <span class="mono">{{ items.length }}</span> 条短信
      </h2>
      <span class="faint">
        {{ auto ? '每 5 秒自动刷新' : '手动刷新' }}
        <template v-if="nextRefresh > 0"> · 上游建议 {{ nextRefresh }}s 后再拉</template>
      </span>
    </div>

    <EmptyState
      v-if="notFound"
      icon="alert"
      title="这个号码已不再公开"
      hint="它可能已被管理员取消公开，或者已经过期。去号码墙看看其它号码吧。"
    >
      <template #action>
        <RouterLink to="/" class="btn btn-primary btn-sm">返回号码墙</RouterLink>
      </template>
    </EmptyState>

    <SmsList
      v-else
      :items="items"
      :loading="loading && items.length === 0"
      empty-title="这个号码还没收到短信"
      empty-hint="把号码拿去注册服务，收到验证码后回到这里刷新一下就会显示。"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import AppSwitch from '@/components/AppSwitch.vue'
import CopyButton from '@/components/CopyButton.vue'
import EmptyState from '@/components/EmptyState.vue'
import Icon from '@/components/Icon.vue'
import RefreshButton from '@/components/RefreshButton.vue'
import SmsList from '@/components/SmsList.vue'
import { apiGet, ApiError } from '@/api/client'
import type { PublicNumber, PublicSms, PublicSmsResponse } from '@/api/types'
import { clockTime, shortTime } from '@/utils/time'

interface Notice {
  tone: 'warn' | 'bad'
  text: string
}

const route = useRoute()
const router = useRouter()
const slug = String(route.params.slug ?? '')

const detail = ref<PublicNumber | null>(null)
const items = ref<PublicSms[]>([])
const loading = ref(false)
const auto = ref(false)
const notFound = ref(false)
const notice = ref<Notice | null>(null)
const fetchedAt = ref<string | null>(null)
const cached = ref(false)
const nextRefresh = ref(0)
let timer: number | undefined

const phone = computed(() => detail.value?.phone_display ?? '加载中…')
const country = computed(() => detail.value?.country_code ?? '')
const label = computed(() => detail.value?.label ?? '')
const expireAt = computed(() => detail.value?.expire_at ?? null)
const daysLeft = computed(() => detail.value?.days_left ?? null)
const smsCount = computed(() => (detail.value ? detail.value.sms_count : null))

function goBack() {
  if (window.history.length > 1) router.back()
  else void router.push('/')
}

function handleError(err: unknown) {
  if (err instanceof ApiError) {
    if (err.code === 'RATE_LIMITED') {
      auto.value = false
      notice.value = {
        tone: 'warn',
        text: '刷新有点快，上游限流了。等几秒再点刷新就好，别着急。',
      }
      return
    }
    if (err.code === 'NOT_FOUND') {
      notFound.value = true
      auto.value = false
      return
    }
    notice.value = { tone: 'bad', text: `加载失败：${err.message}` }
    return
  }
  notice.value = { tone: 'bad', text: '网络异常，请稍后重试' }
}

async function loadDetail() {
  try {
    detail.value = await apiGet<PublicNumber>(`/public/numbers/${slug}`)
  } catch (err) {
    if (err instanceof ApiError && err.code === 'NOT_FOUND') notFound.value = true
  }
}

async function load(manual = false) {
  if (loading.value || notFound.value) return
  if (manual) notice.value = null
  loading.value = true
  try {
    const data = await apiGet<PublicSmsResponse>(`/public/numbers/${slug}/sms`, { limit: 50 })
    items.value = data.items
    fetchedAt.value = data.fetched_at
    cached.value = data.cached
    nextRefresh.value = data.next_refresh_after
    notice.value = null
    if (!detail.value) await loadDetail()
  } catch (err) {
    handleError(err)
  } finally {
    loading.value = false
  }
}

watch(auto, (on) => {
  if (timer) {
    window.clearInterval(timer)
    timer = undefined
  }
  if (on) {
    void load(true)
    timer = window.setInterval(() => {
      if (!document.hidden) void load()
    }, 5000)
  }
})

onMounted(() => {
  void loadDetail()
  void load()
})

onUnmounted(() => {
  if (timer) window.clearInterval(timer)
})
</script>

<style scoped>
.detail {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.topbar {
  display: flex;
  align-items: center;
}

.head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 18px;
  padding: 18px;
  flex-wrap: wrap;
  position: sticky;
  top: 60px;
  z-index: 15;
  background: var(--panel-solid);
  backdrop-filter: blur(18px) saturate(150%);
  -webkit-backdrop-filter: blur(18px) saturate(150%);
  overflow: hidden;
}

.head::after {
  content: '';
  position: absolute;
  inset: 0;
  pointer-events: none;
  background: radial-gradient(90% 120% at 100% 0%, rgba(6, 182, 212, 0.09), transparent 55%);
}

.head-main {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.chips {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.cc {
  letter-spacing: 0.08em;
  color: var(--brand);
  border-color: rgba(99, 102, 241, 0.28);
  background: var(--brand-soft);
}

h1 {
  font-size: clamp(24px, 4vw, 34px);
  font-weight: 700;
  letter-spacing: 0.01em;
  line-height: 1.1;
  word-break: break-all;
}

.head-sub {
  display: flex;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
  font-size: 11.5px;
  color: var(--text-faint);
}

.meta {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.head-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  position: relative;
  z-index: 1;
}

.auto {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 0 4px;
  font-size: 12px;
  color: var(--text-dim);
  cursor: pointer;
  user-select: none;
}

.list-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding: 4px 2px;
}

.list-head h2 {
  font-size: 13.5px;
  font-weight: 600;
  letter-spacing: 0.01em;
  color: var(--text-dim);
}

.list-head h2 .mono {
  color: var(--text);
  font-size: 15px;
}

.list-head .faint {
  font-size: 11.5px;
}
</style>

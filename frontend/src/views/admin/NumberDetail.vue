<template>
  <div class="detail">
    <div class="topbar">
      <RouterLink to="/admin/numbers" class="btn btn-ghost btn-sm">
        <Icon name="arrowLeft" :size="14" />
        返回号码列表
      </RouterLink>
      <div class="topbar-actions">
        <AppButton
          size="sm"
          variant="outline"
          :loading="polling"
          :disabled="loading"
          @click="poll"
        >
          <template #icon><Icon name="zap" :size="14" /></template>
          立即抓取
        </AppButton>
        <RefreshButton :cooldown-seconds="2" :loading="loading" @refresh="load" />
      </div>
    </div>

    <header class="card head">
      <div class="head-main">
        <div class="chips">
          <span class="chip mono cc">{{ detail?.country_code ?? '--' }}</span>
          <StatusTag v-if="detail" :status="detail.status" />
          <span v-if="detail?.label" class="chip">{{ detail.label }}</span>
          <span v-if="detail?.order_no" class="chip mono">订单 {{ detail.order_no }}</span>
        </div>
        <h1 class="mono">{{ detail?.phone_display ?? '加载中…' }}</h1>
        <div class="head-sub">
          <span>账号 #{{ detail?.account_id ?? '--' }}</span>
          <span class="sep" aria-hidden="true">·</span>
          <span>到期 {{ shortTime(detail?.expire_at ?? null) }}</span>
          <span class="sep" aria-hidden="true">·</span>
          <span>最近抓取 {{ shortTime(detail?.last_polled_at ?? null) }}</span>
        </div>
      </div>

      <div class="head-actions">
        <CopyButton v-if="detail" :text="detail.phone_display" label="复制号码" variant="outline" />
        <label class="pub">
          <AppSwitch
            :model-value="detail?.is_public ?? false"
            size="sm"
            ariaLabel="公开到前台"
            :disabled="!detail"
            @update:model-value="togglePublic"
          />
          <span :class="{ on: detail?.is_public }">{{ detail?.is_public ? '公开中' : '未公开' }}</span>
        </label>
      </div>
    </header>

    <div v-if="detail?.is_public" class="notice info">
      <Icon name="globe" :size="15" />
      <span>
        前台链接
        <a :href="`/n/${detail.public_slug}`" target="_blank" rel="noopener" class="mono link">
          /n/{{ detail.public_slug }}
        </a>
      </span>
    </div>

    <div v-if="detail?.last_error" class="notice bad" role="alert">
      <Icon name="alert" :size="15" />
      <span>{{ detail.last_error }}</span>
    </div>

    <div class="list-head">
      <h2>
        <span class="mono">{{ items.length }}</span> 条短信
      </h2>
      <label class="auto">
        <AppSwitch v-model="auto" size="sm" ariaLabel="自动刷新短信" />
        <span>{{ auto ? '每 5 秒自动刷新' : '自动刷新' }}</span>
      </label>
    </div>

    <SmsList
      :items="items"
      :loading="loading && items.length === 0"
      empty-title="这个号码还没有收到短信"
      empty-hint="有些服务需要你先发起注册才会发短信。点「立即抓取」或稍等自动轮询。"
    />
  </div>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { useMessage } from 'naive-ui'
import AppButton from '@/components/AppButton.vue'
import AppSwitch from '@/components/AppSwitch.vue'
import CopyButton from '@/components/CopyButton.vue'
import Icon from '@/components/Icon.vue'
import RefreshButton from '@/components/RefreshButton.vue'
import SmsList from '@/components/SmsList.vue'
import StatusTag from '@/components/StatusTag.vue'
import { apiGet, apiPatch, apiPost, ApiError } from '@/api/client'
import type { AdminNumber, AdminSms, AdminSmsResponse } from '@/api/types'
import { shortTime } from '@/utils/time'

const route = useRoute()
const message = useMessage()
const id = Number(route.params.id)

const detail = ref<AdminNumber | null>(null)
const items = ref<AdminSms[]>([])
const loading = ref(false)
const polling = ref(false)
const auto = ref(false)
let timer: number | undefined

async function load() {
  if (loading.value || !Number.isFinite(id)) return
  loading.value = true
  try {
    const data = await apiGet<AdminSmsResponse>(`/admin/numbers/${id}/sms`, {
      live: 1,
      limit: 200,
    })
    detail.value = data.number
    items.value = data.items
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '加载失败')
  } finally {
    loading.value = false
  }
}

async function togglePublic(value: boolean) {
  try {
    const data = await apiPatch<AdminNumber>(`/admin/numbers/${id}`, { is_public: value })
    detail.value = data
    message.success(value ? '已公开到前台' : '已取消公开')
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '操作失败')
  }
}

async function poll() {
  if (polling.value) return
  polling.value = true
  try {
    const data = await apiPost<{ added: number }>(`/admin/numbers/${id}/sms/poll`)
    if (data.added > 0) message.success(`新增 ${data.added} 条短信`)
    else message.info('暂时没有新短信')
    await load()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '抓取失败')
  } finally {
    polling.value = false
  }
}

watch(auto, (on) => {
  if (timer) {
    window.clearInterval(timer)
    timer = undefined
  }
  if (on) {
    timer = window.setInterval(() => {
      if (!document.hidden) void load()
    }, 5000)
  }
})

onMounted(load)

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
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}

.topbar-actions {
  display: flex;
  align-items: center;
  gap: 8px;
}

.head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 18px;
  flex-wrap: wrap;
  padding: 18px;
  position: relative;
  overflow: hidden;
}

.head::after {
  content: '';
  position: absolute;
  inset: 0;
  pointer-events: none;
  background: radial-gradient(90% 120% at 100% 0%, rgba(99, 102, 241, 0.1), transparent 55%);
}

.head-main {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 0;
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
  font-size: clamp(24px, 4vw, 32px);
  font-weight: 700;
  letter-spacing: 0.01em;
  line-height: 1.1;
  word-break: break-all;
}

.head-sub {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-wrap: wrap;
  font-size: 11.5px;
  color: var(--text-faint);
}

.sep {
  opacity: 0.5;
}

.head-actions {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
  position: relative;
  z-index: 1;
}

.pub {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--text-dim);
  cursor: pointer;
  user-select: none;
}

.pub .on {
  color: var(--ok);
  font-weight: 600;
}

.link {
  color: var(--brand);
  text-decoration: underline;
  text-underline-offset: 3px;
}

.list-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding: 4px 2px;
}

.list-head h2 {
  font-size: 13.5px;
  font-weight: 600;
  color: var(--text-dim);
}

.list-head h2 .mono {
  color: var(--text);
  font-size: 15px;
}

.auto {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--text-dim);
  cursor: pointer;
  user-select: none;
}
</style>

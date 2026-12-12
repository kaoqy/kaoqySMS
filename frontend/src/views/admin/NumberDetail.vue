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
          <span class="meta">
            <Icon name="calendar" :size="12" />
            到期 {{ shortTime(detail?.expire_at ?? null) }}
          </span>
          <DaysLeft
            v-if="detail"
            :days-left="detail.days_left"
            :expire-at="detail.expire_at"
            :expiring-soon="detail.expiring_soon"
          />
          <span class="sep" aria-hidden="true">·</span>
          <span>账号 #{{ detail?.account_id ?? '--' }}</span>
          <span class="sep" aria-hidden="true">·</span>
          <span>最近抓取 {{ shortTime(detail?.last_polled_at ?? null) }}</span>
        </div>
      </div>

      <div class="head-actions">
        <AppButton
          size="sm"
          variant="primary"
          :disabled="!detail?.renewable"
          :title="detail?.renewable ? '续费并延长有效期' : '只有生效中的号码可以续费'"
          aria-label="续费此号码"
          @click="showRenew = true"
        >
          <template #icon><Icon name="sync" :size="14" /></template>
          续费
        </AppButton>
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

    <div v-if="full?.order" class="card order-strip">
      <span class="caps">关联订单</span>
      <span class="mono">{{ full.order.order_no }}</span>
      <StatusTag :status="full.order.status" />
      <span class="faint mono">
        {{ full.order.channel_amount ?? '—' }} {{ full.order.channel_currency ?? '' }}
      </span>
      <span class="faint">支付于 {{ shortTime(full.order.paid_at) }}</span>
    </div>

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
      <h2><span class="mono">{{ items.length }}</span> 条短信</h2>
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

    <RenewDialog
      v-model="showRenew"
      :number-id="detail?.id ?? null"
      :phone-display="detail?.phone_display ?? ''"
      :country-code="detail?.country_code ?? ''"
      @paid="load"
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
import DaysLeft from '@/components/DaysLeft.vue'
import Icon from '@/components/Icon.vue'
import RefreshButton from '@/components/RefreshButton.vue'
import RenewDialog from '@/components/RenewDialog.vue'
import SmsList from '@/components/SmsList.vue'
import StatusTag from '@/components/StatusTag.vue'
import { apiGet, apiPatch, apiPost, ApiError } from '@/api/client'
import type { AdminNumber, AdminNumberDetail, AdminSms, AdminSmsResponse } from '@/api/types'
import { shortTime } from '@/utils/time'

const route = useRoute()
const message = useMessage()
const id = Number(route.params.id)

const detail = ref<AdminNumber | null>(null)
const full = ref<AdminNumberDetail | null>(null)
const items = ref<AdminSms[]>([])
const loading = ref(false)
const polling = ref(false)
const auto = ref(false)
const showRenew = ref(false)
let timer: number | undefined

async function load() {
  if (loading.value || !Number.isFinite(id)) return
  loading.value = true
  try {
    const [sms, info] = await Promise.all([
      apiGet<AdminSmsResponse>(`/admin/numbers/${id}/sms`, { live: 1, limit: 200 }),
      apiGet<AdminNumberDetail>(`/admin/numbers/${id}`),
    ])
    detail.value = sms.number
    full.value = info
    items.value = sms.items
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
    if (full.value) full.value = { ...full.value, ...data }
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
  gap: var(--sp-3);
}

.topbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-3);
  flex-wrap: wrap;
}

.topbar-actions {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
}

.head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--sp-4);
  flex-wrap: wrap;
  padding: var(--sp-4);
}

.head-main {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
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
  color: var(--acc);
  border-color: var(--acc-line);
  background: var(--acc-soft);
}

h1 {
  font-size: clamp(22px, 4vw, 31px);
  font-weight: var(--fw-bold);
  letter-spacing: 0.01em;
  line-height: 1.1;
  word-break: break-all;
  color: var(--ink-1);
}

.head-sub {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  flex-wrap: wrap;
  font-size: var(--fs-11);
  color: var(--ink-3);
}

.meta {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.sep {
  opacity: 0.5;
}

.head-actions {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  flex-wrap: wrap;
}

.pub {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-size: var(--fs-12);
  color: var(--ink-2);
  cursor: pointer;
  user-select: none;
}

.pub .on {
  color: var(--ok);
  font-weight: var(--fw-semibold);
}

.link {
  color: var(--acc);
  text-decoration: underline;
  text-decoration-color: var(--acc-line);
  text-underline-offset: 3px;
}

.order-strip {
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  flex-wrap: wrap;
  padding: 10px 14px;
  font-size: var(--fs-11);
  color: var(--ink-2);
}

.list-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-3);
  flex-wrap: wrap;
  padding: 4px 2px;
}

.list-head h2 {
  font-size: var(--fs-13);
  font-weight: var(--fw-semibold);
  color: var(--ink-2);
}

.list-head h2 .mono {
  color: var(--ink-1);
  font-size: var(--fs-16);
}

.auto {
  display: inline-flex;
  align-items: center;
  gap: var(--sp-2);
  font-size: var(--fs-12);
  color: var(--ink-2);
  cursor: pointer;
  user-select: none;
}
</style>

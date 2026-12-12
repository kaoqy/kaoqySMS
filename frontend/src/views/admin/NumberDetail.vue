<template>
  <div>
    <n-button size="small" quaternary @click="$router.back()">← 返回</n-button>

    <n-card size="small" class="head">
      <div class="spread">
        <div>
          <div class="mono phone">{{ detail?.phone_display ?? '--' }}</div>
          <div class="muted small">
            账号 #{{ detail?.account_id }} · 订单 {{ detail?.order_no ?? '--' }}
            · 到期 {{ shortTime(detail?.expire_at ?? null) }}
          </div>
        </div>
        <div class="row">
          <n-switch :value="detail?.is_public ?? false" size="small"
                    @update:value="togglePublic">
            <template #checked>公开中</template>
            <template #unchecked>未公开</template>
          </n-switch>
          <copy-button v-if="detail" :text="detail.phone_display" />
          <refresh-button :cooldown-seconds="2" @refresh="load" />
        </div>
      </div>
      <div v-if="detail?.is_public" class="muted small mt">
        前台链接：<a :href="`/n/${detail.public_slug}`" target="_blank" class="mono">
          /n/{{ detail.public_slug }}</a>
      </div>
    </n-card>

    <div class="spread toolbar">
      <span class="muted">{{ items.length }} 条短信</span>
      <n-switch v-model:value="auto" size="small">
        <template #checked>自动刷新中</template>
        <template #unchecked>自动刷新</template>
      </n-switch>
    </div>

    <sms-list :items="items" empty-text="这个号码还没有收到短信（有些服务需要你先发起注册才会发）" />
  </div>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { NButton, NCard, NSwitch, useMessage } from 'naive-ui'
import { apiGet, apiPatch, ApiError } from '@/api/client'
import type { AdminNumber, AdminSms } from '@/api/types'
import CopyButton from '@/components/CopyButton.vue'
import RefreshButton from '@/components/RefreshButton.vue'
import SmsList from '@/components/SmsList.vue'
import { shortTime } from '@/utils/time'

const route = useRoute()
const message = useMessage()
const id = Number(route.params.id)

const detail = ref<AdminNumber | null>(null)
const items = ref<AdminSms[]>([])
const auto = ref(false)
let timer: number | undefined

async function load() {
  try {
    const data = await apiGet<{ number: AdminNumber; items: AdminSms[] }>(
      `/admin/numbers/${id}/sms`, { live: 1, limit: 200 })
    detail.value = data.number
    items.value = data.items
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '加载失败')
  }
}

async function togglePublic(value: boolean) {
  try {
    const data = await apiPatch<AdminNumber>(`/admin/numbers/${id}`, { is_public: value })
    detail.value = data
    message.success(value ? '已公开' : '已取消公开')
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '操作失败')
  }
}

watch(auto, (on) => {
  if (timer) { window.clearInterval(timer); timer = undefined }
  if (on) timer = window.setInterval(load, 5000)
})

onMounted(load)
onUnmounted(() => { if (timer) window.clearInterval(timer) })
</script>

<style scoped>
.head { margin: 12px 0; }
.phone { font-size: 20px; font-weight: 700; }
.small { font-size: 12px; margin-top: 4px; }
.toolbar { padding: 4px 0 12px; }
.mt { margin-top: 8px; }
</style>

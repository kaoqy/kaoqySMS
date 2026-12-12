<template>
  <div>
    <n-button size="small" quaternary @click="$router.back()">← 返回</n-button>

    <n-card size="small" class="head">
      <div class="spread">
        <div>
          <div class="mono phone">{{ detail?.phone_display || '--' }}</div>
          <div class="muted meta">
            {{ detail?.label || detail?.country_code || '' }}
            <span v-if="detail?.expire_at"> · 到期 {{ shortTime(detail.expire_at) }}</span>
          </div>
        </div>
        <div class="row">
          <copy-button v-if="detail" :text="detail.phone_display" />
          <refresh-button @refresh="load" />
        </div>
      </div>
    </n-card>

    <div class="spread toolbar">
      <span class="muted">{{ sms.length }} 条短信</span>
      <n-switch v-model:value="auto" size="small">
        <template #checked>自动刷新中</template>
        <template #unchecked>自动刷新</template>
      </n-switch>
    </div>

    <sms-list :items="sms" empty-text="这个号码还没收到短信，把号码拿去注册服务后点刷新" />
  </div>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NButton, NCard, NSwitch, useMessage } from 'naive-ui'
import { apiGet, ApiError } from '@/api/client'
import type { PublicSms } from '@/api/types'
import SmsList from '@/components/SmsList.vue'
import CopyButton from '@/components/CopyButton.vue'
import RefreshButton from '@/components/RefreshButton.vue'
import { shortTime } from '@/utils/time'

const route = useRoute()
const router = useRouter()
const message = useMessage()
const slug = String(route.params.slug ?? '')

const sms = ref<PublicSms[]>([])
const detail = ref<{ phone_display: string; label: string | null; country_code: string; expire_at: string | null } | null>(null)
const auto = ref(false)
let timer: number | undefined

async function load() {
  try {
    const data = await apiGet<{ number: { phone_display: string }; items: PublicSms[] }>(
      `/public/numbers/${slug}/sms`, { limit: 50 })
    sms.value = data.items
    if (!detail.value) {
      const d = await apiGet<Record<string, unknown>>(`/public/numbers/${slug}`)
      detail.value = d as never
    }
  } catch (err) {
    if (err instanceof ApiError && err.code === 'RATE_LIMITED') {
      message.warning('刷新太快了，稍等一下')
    } else if (err instanceof ApiError && err.code === 'NOT_FOUND') {
      message.error('这个号码已不再公开')
      void router.replace('/')
    } else {
      message.error('加载失败')
    }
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
.meta { font-size: 12px; margin-top: 4px; }
.toolbar { padding: 4px 0 12px; }
</style>

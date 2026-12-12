<template>
  <div>
    <div class="spread toolbar">
      <span class="muted">共 {{ numbers.length }} 个可用号码</span>
      <refresh-button :cooldown-seconds="3" @refresh="load" />
    </div>

    <div v-if="loading" class="muted center">加载中…</div>
    <div v-else-if="numbers.length === 0" class="empty">
      还没有公开号码 —— 管理员在后台把号码设为公开后会出现在这里
    </div>
    <div v-else class="card-grid">
      <n-card v-for="n in numbers" :key="n.slug" size="small" hoverable
              @click="open(n.slug)">
        <div class="spread">
          <div class="mono phone">{{ n.phone_display }}</div>
          <n-tag size="small" :type="n.sms_count > 0 ? 'success' : 'default'" round>
            {{ n.sms_count }} 条
          </n-tag>
        </div>
        <div class="muted meta">
          {{ n.label || n.country_code }}
          <span v-if="n.days_left !== null"> · 剩 {{ n.days_left }} 天</span>
        </div>
        <div class="muted meta">
          最后短信：{{ n.last_sms_at ? shortTime(n.last_sms_at) : '暂无' }}
        </div>
        <div class="row actions">
          <copy-button :text="n.phone_display" label="复制号码" />
          <span class="chip">查看短信 →</span>
        </div>
      </n-card>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { NCard, NTag } from 'naive-ui'
import { apiGet } from '@/api/client'
import type { PublicNumber } from '@/api/types'
import CopyButton from '@/components/CopyButton.vue'
import RefreshButton from '@/components/RefreshButton.vue'
import { shortTime } from '@/utils/time'

const router = useRouter()
const numbers = ref<PublicNumber[]>([])
const loading = ref(false)

async function load() {
  loading.value = true
  try {
    const data = await apiGet<{ items: PublicNumber[] }>('/public/numbers')
    numbers.value = data.items
  } catch {
    numbers.value = []
  } finally {
    loading.value = false
  }
}

function open(slug: string) {
  void router.push(`/n/${slug}`)
}

onMounted(load)
</script>

<style scoped>
.toolbar { padding: 4px 0 14px; }
.center { text-align: center; padding: 40px 0; }
.empty {
  text-align: center; padding: 48px 16px; color: var(--muted);
  border: 1px dashed var(--line); border-radius: 14px;
}
.phone { font-size: 18px; font-weight: 700; }
.meta { font-size: 12px; margin-top: 6px; }
.actions { margin-top: 12px; justify-content: space-between; }
</style>

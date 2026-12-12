<template>
  <div>
    <div class="spread toolbar">
      <div class="row">
        <n-select v-model:value="status" :options="statusOptions" size="small" clearable
                  style="width: 150px" placeholder="全部状态" @update:value="load" />
        <n-switch v-model:value="publicOnly" size="small" @update:value="load">
          <template #checked>仅公开</template>
          <template #unchecked>全部</template>
        </n-switch>
      </div>
      <n-button size="small" quaternary @click="load">刷新</n-button>
    </div>

    <n-card size="small">
      <n-table :bordered="false" :single-line="false" size="small">
        <thead>
          <tr>
            <th>号码</th><th>账号</th><th>状态</th><th>到期</th><th>短信</th>
            <th>公开</th><th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="n in numbers" :key="n.id">
            <td class="mono">{{ n.phone_display }}</td>
            <td class="muted small">#{{ n.account_id }}</td>
            <td><status-tag :status="n.status" kind="number" /></td>
            <td class="muted small">{{ shortTime(n.expire_at) }}</td>
            <td class="small">{{ n.sms_count }} 条</td>
            <td>
              <n-switch :value="n.is_public" size="small" @update:value="(v: boolean) => toggle(n, v)" />
            </td>
            <td>
              <div class="row wrap">
                <n-button size="tiny" @click="$router.push(`/admin/numbers/${n.id}`)">看短信</n-button>
                <copy-button :text="n.phone_display" label="复制" />
                <n-button v-if="n.is_public" size="tiny" quaternary tag="a"
                          :href="`/n/${n.public_slug}`" target="_blank">前台</n-button>
              </div>
            </td>
          </tr>
          <tr v-if="numbers.length === 0">
            <td colspan="7" class="muted center">
              还没有号码 —— 去「选号下单」买一个，点「已完成支付」后就会出现在这里
            </td>
          </tr>
        </tbody>
      </n-table>
    </n-card>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { NButton, NCard, NSelect, NSwitch, NTable, useMessage } from 'naive-ui'
import { apiGet, apiPatch, ApiError } from '@/api/client'
import type { AdminNumber, Paged } from '@/api/types'
import CopyButton from '@/components/CopyButton.vue'
import StatusTag from '@/components/StatusTag.vue'
import { shortTime } from '@/utils/time'

const message = useMessage()
const numbers = ref<AdminNumber[]>([])
const status = ref<string | null>(null)
const publicOnly = ref(false)
const statusOptions = ['active', 'unpaid', 'expired', 'released'].map((s) => ({
  label: s, value: s,
}))

async function load() {
  try {
    const data = await apiGet<Paged<AdminNumber>>('/admin/numbers', {
      page: 1, size: 100,
      status: status.value ?? undefined,
      public: publicOnly.value ? true : undefined,
    })
    numbers.value = data.items
  } catch {
    message.error('加载号码失败')
  }
}

async function toggle(n: AdminNumber, value: boolean) {
  try {
    await apiPatch(`/admin/numbers/${n.id}`, { is_public: value })
    n.is_public = value
    message.success(value ? '已公开到前台' : '已取消公开')
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '操作失败')
  }
}

onMounted(load)
</script>

<style scoped>
.toolbar { padding: 4px 0 12px; }
.small { font-size: 12px; }
.wrap { flex-wrap: wrap; }
.center { text-align: center; }
</style>

<template>
  <div>
    <div class="spread toolbar">
      <n-select v-model:value="status" :options="statusOptions" size="small" clearable
                style="width: 150px" placeholder="全部状态" @update:value="load" />
      <n-button size="small" quaternary @click="load">刷新</n-button>
    </div>

    <n-card size="small">
      <n-table :bordered="false" :single-line="false" size="small">
        <thead>
          <tr>
            <th>订单号</th><th>号码</th><th>金额</th><th>状态</th>
            <th>创建</th><th>截止</th><th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="o in orders" :key="o.id">
            <td class="mono small">{{ o.order_no }}</td>
            <td class="mono small">{{ o.phone_number }}</td>
            <td class="small">{{ o.channel_amount ?? o.amount }} {{ o.channel_currency ?? o.currency }}</td>
            <td><status-tag :status="o.status" kind="order" /></td>
            <td class="muted small">{{ shortTime(o.created_at) }}</td>
            <td class="muted small">{{ shortTime(o.expire_at) }}</td>
            <td>
              <div class="row wrap">
                <n-button v-if="o.status === 'pending' || o.status === 'created'" size="tiny"
                          type="primary" @click="check(o)">已完成支付</n-button>
                <n-button v-if="o.pay_url" size="tiny" quaternary tag="a" :href="o.pay_url"
                          target="_blank">打开付款</n-button>
                <n-button v-if="o.pay_url" size="tiny" quaternary
                          @click="refreshUrl(o)">换链接</n-button>
                <n-button v-if="o.status !== 'paid' && o.status !== 'cancelled'" size="tiny"
                          quaternary type="error" @click="cancel(o)">取消</n-button>
              </div>
            </td>
          </tr>
          <tr v-if="orders.length === 0">
            <td colspan="7" class="muted center">还没有订单</td>
          </tr>
        </tbody>
      </n-table>
    </n-card>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { NButton, NCard, NSelect, NTable, useMessage } from 'naive-ui'
import { apiGet, apiPost, ApiError } from '@/api/client'
import type { Paged } from '@/api/types'
import StatusTag from '@/components/StatusTag.vue'
import { shortTime } from '@/utils/time'

interface OrderRow {
  id: number
  order_no: string
  phone_number: string
  amount: number
  currency: string
  channel_amount: number | null
  channel_currency: string | null
  status: string
  pay_url: string | null
  created_at: string | null
  expire_at: string | null
}

const message = useMessage()
const orders = ref<OrderRow[]>([])
const status = ref<string | null>(null)
const statusOptions = ['pending', 'paid', 'expired', 'cancelled', 'failed'].map((s) => ({
  label: s, value: s,
}))

async function load() {
  try {
    const data = await apiGet<Paged<OrderRow>>('/admin/orders', {
      page: 1, size: 100, status: status.value ?? undefined,
    })
    orders.value = data.items
  } catch {
    message.error('加载订单失败')
  }
}

async function check(o: OrderRow) {
  try {
    const data = await apiPost<{ status: string; message?: string }>(
      `/admin/orders/${o.order_no}/check`)
    if (data.status === 'paid') message.success('支付成功')
    else message.warning(data.message ?? data.status)
    await load()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '查询失败')
  }
}

async function refreshUrl(o: OrderRow) {
  try {
    const data = await apiGet<{ pay_url: string }>(`/admin/orders/${o.order_no}/pay-url`)
    message.success('已生成新链接，旧链接作废')
    window.open(data.pay_url, '_blank')
    await load()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '生成失败')
  }
}

async function cancel(o: OrderRow) {
  if (!window.confirm(`取消订单 ${o.order_no}？`)) return
  try {
    await apiPost(`/admin/orders/${o.order_no}/cancel`)
    message.success('已取消')
    await load()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '取消失败')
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

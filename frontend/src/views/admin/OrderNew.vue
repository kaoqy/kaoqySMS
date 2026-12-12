<template>
  <div>
    <n-card size="small" title="1. 选账号" class="step">
      <div class="row wrap">
        <n-select v-model:value="accountId" :options="accountOptions" size="small"
                  style="min-width: 280px" placeholder="选择账号" @update:value="onAccount" />
        <n-input v-model:value="country" size="small" style="width: 90px" />
        <n-button size="small" type="primary" :loading="loadingNumbers"
                  :disabled="!accountId" @click="loadNumbers(true)">
          拉一批号码
        </n-button>
        <n-button size="small" :disabled="!candidates.length" @click="loadNumbers(true)">
          换一批
        </n-button>
        <span class="muted small" v-if="fetchedAt">本批时间 {{ shortTime(fetchedAt) }}</span>
      </div>
    </n-card>

    <n-card size="small" title="2. 选号码 + 套餐" class="step">
      <div v-if="loadingNumbers" class="muted center">拉取中…</div>
      <div v-else-if="candidates.length === 0" class="muted center">
        还没有号码 —— 先选账号再点「拉一批号码」
      </div>
      <div v-else class="cards">
        <div v-for="c in candidates" :key="c.phone_number" class="cand"
             :class="{ active: selected === c.phone_number }" @click="selected = c.phone_number">
          <div class="mono phone">{{ c.phone_display }}</div>
          <div class="muted small">${{ c.buy_price }} 门牌价</div>
          <div class="pkgs">
            <label v-for="p in c.packages" :key="p.id" class="pkg"
                   :class="{ disabled: p.already_bought }">
              <input type="radio" :name="`pkg_${c.phone_number}`" :value="p.id"
                     :disabled="p.already_bought"
                     :checked="pkgOf(c.phone_number) === p.id"
                     @change="setPkg(c.phone_number, p.id)" />
              <span>{{ p.label }} · ${{ p.buy_price }}</span>
              <n-tag v-if="p.recommended" size="tiny" type="success" round>推荐</n-tag>
              <n-tag v-if="p.already_bought" size="tiny" round>已买过</n-tag>
            </label>
          </div>
        </div>
      </div>
    </n-card>

    <n-card size="small" title="3. 下单" class="step">
      <div class="row wrap">
        <n-button size="small" type="primary" :disabled="!canOrder" :loading="ordering"
                  @click="submit">
          下单并生成支付宝链接
        </n-button>
        <span class="muted small">需要先选账号 + 号码 + 可用套餐</span>
      </div>
    </n-card>

    <n-card v-if="order" size="small" title="4. 支付" class="step pay">
      <div class="spread">
        <div>
          <div class="mono big">{{ order.phone_display }}</div>
          <div class="muted small">订单 {{ order.order_no }}</div>
        </div>
        <div class="right">
          <div class="amount">
            {{ order.channel_amount }} {{ order.channel_currency }}
          </div>
          <div class="muted small">
            支付剩余 <countdown :to="order.expire_at" />
          </div>
        </div>
      </div>
      <div class="urlbox mono">{{ order.pay_url }}</div>
      <div class="row wrap">
        <copy-button :text="order.pay_url" label="复制链接" />
        <n-button size="tiny" tag="a" :href="order.pay_url" target="_blank" type="primary">
          打开支付宝付款
        </n-button>
        <n-button size="tiny" :loading="checking" @click="check">已完成支付</n-button>
      </div>
      <n-alert v-if="checkResult" :type="checkType" :bordered="false" class="mt">
        {{ checkResult }}
      </n-alert>
    </n-card>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import {
  NAlert, NButton, NCard, NInput, NSelect, NTag, useMessage,
} from 'naive-ui'
import { apiGet, apiPost, ApiError } from '@/api/client'
import type { Account, Candidate, OrderInfo, Paged } from '@/api/types'
import CopyButton from '@/components/CopyButton.vue'
import Countdown from '@/components/Countdown.vue'
import { shortTime } from '@/utils/time'

const message = useMessage()
const accounts = ref<Account[]>([])
const accountId = ref<number | null>(null)
const country = ref('CA')
const candidates = ref<Candidate[]>([])
const selected = ref<string | null>(null)
const pkgMap = ref<Record<string, string>>({})
const fetchedAt = ref<string | null>(null)
const loadingNumbers = ref(false)
const ordering = ref(false)
const order = ref<OrderInfo | null>(null)
const checking = ref(false)
const checkResult = ref('')
const checkType = ref<'success' | 'warning' | 'error'>('warning')

const accountOptions = computed(() =>
  accounts.value.map((a) => ({
    label: `#${a.id} ${a.email} (${a.status})`, value: a.id, disabled: a.status !== 'active',
  })))

const canOrder = computed(() =>
  !!accountId.value && !!selected.value && !!pkgMap.value[selected.value] && !ordering.value)

function pkgOf(phone: string): string | undefined { return pkgMap.value[phone] }

function setPkg(phone: string, pkgId: string) {
  pkgMap.value = { ...pkgMap.value, [phone]: pkgId }
}

async function loadAccounts() {
  try {
    const data = await apiGet<Paged<Account>>('/admin/accounts', { page: 1, size: 100 })
    accounts.value = data.items
  } catch {
    message.error('加载账号失败')
  }
}

function onAccount() {
  candidates.value = []
  selected.value = null
  pkgMap.value = {}
  order.value = null
}

async function loadNumbers(force = false) {
  if (!accountId.value) return
  loadingNumbers.value = true
  order.value = null
  try {
    const data = await apiGet<{ items: Candidate[]; fetched_at: string }>(
      `/admin/accounts/${accountId.value}/available-numbers`,
      { country: country.value, limit: 30, nocache: force ? 1 : undefined })
    candidates.value = data.items
    fetchedAt.value = data.fetched_at
    pkgMap.value = {}
    const first = data.items[0]
    if (first) {
      const pick = first.packages.find((p) => p.recommended && !p.already_bought)
        ?? first.packages.find((p) => !p.already_bought)
      selected.value = first.phone_number
      if (pick) setPkg(first.phone_number, pick.id)
    }
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '拉取号码失败')
  } finally {
    loadingNumbers.value = false
  }
}

async function submit() {
  if (!canOrder.value || !accountId.value || !selected.value) return
  ordering.value = true
  checkResult.value = ''
  try {
    order.value = await apiPost<OrderInfo>('/admin/orders', {
      account_id: accountId.value,
      phone_number: selected.value,
      country: country.value,
      package_id: pkgMap.value[selected.value],
      pay_method_id: 2,
    })
    message.success('下单成功，去支付吧')
  } catch (err) {
    message.error(err instanceof ApiError ? `${err.message}（${err.code}）` : '下单失败')
  } finally {
    ordering.value = false
  }
}

async function check() {
  if (!order.value) return
  checking.value = true
  try {
    const data = await apiPost<{ status: string; message?: string }>(
      `/admin/orders/${order.value.order_no}/check`)
    if (data.status === 'paid') {
      checkType.value = 'success'
      checkResult.value = '支付成功，号码已进入「我的号码」'
      message.success('支付成功')
    } else if (data.status === 'pending') {
      checkType.value = 'warning'
      checkResult.value = '渠道还在处理中，稍后再点一次'
    } else {
      checkType.value = 'error'
      checkResult.value = data.message ?? `状态：${data.status}`
    }
  } catch (err) {
    checkType.value = 'error'
    checkResult.value = err instanceof ApiError ? err.message : '查询失败'
  } finally {
    checking.value = false
  }
}

onMounted(loadAccounts)
</script>

<style scoped>
.step { margin-bottom: 12px; }
.wrap { flex-wrap: wrap; }
.small { font-size: 12px; }
.center { text-align: center; padding: 16px; }
.cards { display: grid; grid-template-columns: 1fr; gap: 10px; }
@media (min-width: 900px) { .cards { grid-template-columns: 1fr 1fr 1fr; } }
.cand {
  border: 1px solid var(--line); border-radius: 12px; padding: 12px; cursor: pointer;
  background: var(--panel);
}
.cand.active { border-color: var(--brand); box-shadow: 0 0 0 2px rgba(37, 99, 235, 0.15); }
.phone { font-size: 16px; font-weight: 700; }
.pkgs { margin-top: 8px; display: flex; flex-direction: column; gap: 6px; }
.pkg { display: flex; align-items: center; gap: 6px; font-size: 13px; }
.pkg.disabled { opacity: 0.45; }
.pay { border: 1px solid var(--brand); }
.big { font-size: 18px; font-weight: 700; }
.amount { font-size: 22px; font-weight: 700; text-align: right; }
.right { text-align: right; }
.urlbox {
  margin: 10px 0; padding: 10px; border-radius: 8px; background: rgba(0, 0, 0, 0.04);
  font-size: 12px; word-break: break-all; max-height: 90px; overflow: auto;
}
.mt { margin-top: 10px; }
</style>

<template>
  <div class="number-detail">
    <RouterLink to="/admin/numbers" class="btn btn-ghost btn-sm return-link">
      <Icon name="arrowLeft" :size="15" /> 返回号码清单
    </RouterLink>

    <section class="number-sheet" :aria-labelledby="detail ? 'detail-number-title' : undefined" :aria-label="detail ? undefined : '号码资料'" :aria-busy="loading">
      <DeskState v-if="infoError" kind="error" title="无法读取号码资料" :hint="infoError">
        <template #action><AppButton variant="outline" size="sm" :loading="loading" @click="load()">重试</AppButton></template>
      </DeskState>
      <template v-if="detail">
        <header class="detail-head">
          <div class="detail-identity">
            <p class="eyebrow">NUMBER RECORD <span class="mono">/ {{ detail.country_code }}</span></p>
            <h2 id="detail-number-title" class="number-title mono">{{ formatPhone(detail.phone_number, detail.phone_display) }}</h2>
            <div class="status-line">
              <ProviderBadge :provider="detail.provider" :name="providerState.nameOf(detail.provider)" />
              <StatusTag :status="detail.status" />
              <span v-if="detail.label" class="faint">{{ detail.label }}</span>
            </div>
          </div>
          <div class="detail-actions">
            <CopyButton :text="detail.phone_number" label="复制号码" variant="outline" />
            <AppButton v-if="isDial" size="sm" variant="outline" :disabled="detail.status !== 'active'"
              :title="detail.status === 'active' ? '经此号码发送短信' : '只有生效中的号码可以发送短信'"
              @click="showSendSms = true">
              <template #icon><Icon name="message" :size="15" /></template>
              发短信
            </AppButton>
            <AppButton size="sm" variant="primary" :disabled="!detail.renewable" :title="detail.renewable ? '延长有效期' : '此号码暂不可续费'" @click="showRenew = true">
              <template #icon><Icon name="sync" :size="15" /></template>
              续费号码
            </AppButton>
          </div>
        </header>
        <p v-if="detail.renewal_pending" class="notice warn" role="status">
          <Icon name="alert" :size="16" />{{ detail.renewal_hint }}
        </p>
        <dl class="detail-metadata">
          <div>
            <dt>{{ isDial ? '真实到期（余额耗尽+7天宽限）' : `上游服务期（${providerState.nameOf(detail.provider)}）` }}</dt>
            <dd v-if="isDial"><span class="pill" :class="dialExpiry.tone">{{ dialExpiry.text }}</span></dd>
            <dd v-else><DaysLeft :days-left="detail.days_left" :expire-at="detail.expire_at" :remaining-seconds="detail.remaining_seconds" :expired="detail.expired" :expiring-soon="detail.expiring_soon" /></dd>
            <dd v-if="isDial" class="faint secondary">月租自动从余额扣费；余额为负 7 天宽限后释放，充值回正重置宽限。同步后刷新倒计时（releaseAt 优先）</dd>
            <dd v-if="detail.expire_at" class="faint mono secondary" :title="fullTime(detail.expire_at, 'upstream')">{{ shortTime(detail.expire_at, 'upstream') }} 到期</dd>
            <dd v-if="serviceProgress !== null" class="service-progress">
              <span class="progress-track" role="progressbar" aria-label="上游服务期剩余（以 90 天为满格）"
                :aria-valuenow="Math.round(serviceProgress)" aria-valuemin="0" aria-valuemax="100">
                <span class="progress-fill" :class="{ warn: detail.expiring_soon, bad: detail.expired }" :style="{ width: `${serviceProgress}%` }" />
              </span>
            </dd>
          </div>
          <div>
            <dt>归属账号</dt><dd class="mono">#{{ detail.account_id }}</dd>
            <dd v-if="isDial && dialQuota" class="secondary">
              <span class="pill" :class="quotaTone(dialQuota)">{{ quotaText(dialQuota) }}</span>
            </dd>
          </div>
          <div>
            <dt>最近抓取</dt>
            <dd v-if="detail.last_polled_at" class="mono" :title="fullTime(detail.last_polled_at)">{{ shortTime(detail.last_polled_at) }}</dd>
            <dd v-else>暂无记录</dd>
          </div>
          <div>
            <dt>关联订单</dt>
            <dd v-if="detail.order_no" class="mono">{{ detail.order_no }}</dd>
            <dd v-else>—</dd>
            <dd v-if="full?.order" class="order-status">
              <StatusTag :status="full.order.status" />
              <span v-if="full.order.channel_amount !== null" class="mono">{{ formatAmount(full.order.channel_amount, full.order.channel_currency) }}</span>
              <span v-if="full.order.paid_at" class="faint secondary">支付于 {{ shortTime(full.order.paid_at) }}</span>
            </dd>
          </div>
        </dl>
        <section v-if="detail.owner_user_id" class="entitlement" aria-labelledby="site-entitlement-title">
          <header class="entitlement-head">
            <div>
              <p class="eyebrow">SITE ENTITLEMENT</p>
              <h3 id="site-entitlement-title" class="entitlement-title">站点使用期</h3>
              <p class="faint">用户在前台看到的时间，与上方上游服务期分开计算。用户续期不会改变上游服务期。</p>
            </div>
            <div class="entitlement-actions">
              <AppNumber v-model="adjustDays" :min="-3650" :max="3650" suffix="天" ariaLabel="调整站点使用期的天数" />
              <AppButton size="sm" variant="outline" :loading="adjusting" :disabled="adjusting || releasing" @click="adjust">
                <template #icon><Icon name="calendar" :size="14" /></template>调整使用期
              </AppButton>
              <AppButton size="sm" variant="ghost" :loading="releasing" :disabled="adjusting || releasing" @click="release">
                <template #icon><Icon name="logout" :size="14" /></template>收回号码
              </AppButton>
            </div>
          </header>
          <dl class="entitlement-grid">
            <div>
              <dt>站点用户</dt>
              <dd class="mono">{{ full?.owner?.username || `#${detail.owner_user_id}` }}</dd>
              <dd v-if="full?.owner?.email" class="faint secondary">{{ full.owner.email }}</dd>
            </div>
            <div>
              <dt>用户使用期</dt>
              <dd><DaysLeft :days-left="detail.user_days_left" :expire-at="detail.user_expire_at" :remaining-seconds="detail.user_remaining_seconds" :expired="detail.user_expired" /></dd>
              <dd v-if="detail.user_expire_at" class="faint mono secondary">{{ fullTime(detail.user_expire_at, 'upstream') }}</dd>
              <dd v-else class="faint secondary">未设置</dd>
            </div>
            <div>
              <dt>真实续费</dt>
              <dd>
                <span class="pill" :class="detail.needs_upstream_renewal ? 'warn' : 'ok'">
                  {{ detail.needs_upstream_renewal ? '需要去上游续费' : '服务期足够' }}
                </span>
              </dd>
              <dd v-if="detail.upstream_expiring" class="faint secondary">上游即将到期</dd>
            </div>
            <div>
              <dt>调整说明</dt>
              <dd class="faint">正数延长、负数缩短；最短缩到当前时间，不触碰上游服务期。</dd>
            </div>
          </dl>
        </section>
        <div class="detail-access">
          <div>
            <strong>前台访问</strong>
            <p v-if="detail.is_public && detail.status === 'active' && detail.public_slug" class="public-url">
              <a :href="`/n/${detail.public_slug}`" target="_blank" rel="noopener noreferrer" class="mono">/n/{{ detail.public_slug }} <Icon name="external" :size="14" /></a>
            </p>
            <p v-else class="faint">{{ detail.owner_user_id != null ? '此号码已兑换，短信保持私有。' : detail.status !== 'active' ? '只有生效号码才会在前台展示。' : '此号码目前没有公开链接。' }}</p>
          </div>
          <NumberVisibility :model-value="detail.is_public" :phone="formatPhone(detail.phone_number, detail.phone_display)" :available="detail.status === 'active' && detail.owner_user_id == null" :disabled="loading || polling || toggling" @update:model-value="togglePublic" />
        </div>
      </template>
      <DeskState v-else-if="loading && !infoError" kind="loading" icon="clock" title="正在读取号码资料…" />
    </section>

    <section v-if="detail || smsError" class="inbox" aria-labelledby="detail-inbox-title">
      <header class="inbox-head">
        <div>
          <p class="eyebrow">MESSAGE INBOX</p>
          <h2 id="detail-inbox-title" class="section-title">短信收件箱</h2>
          <p v-if="!smsError" class="faint">已加载 <strong class="mono">{{ items.length }}</strong> 条短信</p>
        </div>
        <div class="inbox-actions">
          <AppButton v-if="isDial" size="sm" variant="primary" :disabled="detail?.status !== 'active'" @click="showSendSms = true">
            <template #icon><Icon name="message" :size="15" /></template>
            发短信<template v-if="dialQuota">（剩余 {{ dialQuota.remaining }}）</template>
          </AppButton>
          <AppButton size="sm" variant="outline" :loading="polling" :disabled="loading || toggling || detail?.status !== 'active'" @click="poll">
            <template #icon><Icon name="zap" :size="15" /></template>
            加入后台轮询
          </AppButton>
          <RefreshButton :cooldown-seconds="2" :loading="loading || polling || toggling" @refresh="load()" />
        </div>
      </header>
      <div class="inbox-preferences">
        <div class="auto-refresh">
          <AppSwitch v-model="auto" size="sm" ariaLabel="自动刷新短信" :disabled="!detail" />
          <span>{{ auto ? '每 5 秒读取已保存的短信' : '自动刷新' }}</span>
        </div>
        <time v-if="fetchedAt" :datetime="fetchedAt" class="faint mono" :title="fullTime(fetchedAt)">上次读取 {{ shortTime(fetchedAt) }}</time>
        <span v-if="auto && loading" class="faint" role="status">正在更新…</span>
      </div>
      <div v-if="items.length > 3" class="inbox-search">
        <AppInput v-model="smsQuery" icon="search" type="search" placeholder="搜索发件人 / 内容 / 验证码" aria-label="搜索已加载短信" />
        <p v-if="smsQuery.trim()" class="faint" role="status">匹配 <strong class="mono">{{ filteredItems.length }}</strong> / {{ items.length }} 条</p>
      </div>
      <div v-if="detail?.last_error" class="notice bad poll-error" role="alert">
        <Icon name="alert" :size="16" /> <span>最近抓取错误：{{ detail.last_error }}</span>
      </div>
      <DeskState v-if="smsError" class="sms-error" kind="error" title="无法读取短信" :hint="smsError" />
      <SmsList
        v-if="!smsError || items.length"
        :items="filteredItems"
        :show-direction="isDial"
        :loading="loading && !items.length"
        :empty-title="smsQuery.trim() ? '没有匹配的短信' : '此号码还没有收到短信'"
        :empty-hint="smsQuery.trim() ? '换个关键词，或清除搜索查看全部已加载短信。' : '短信由后台错峰抓取；可加入高频轮询，稍后再刷新查看。'"
      />
    </section>

    <section v-if="detail && isDial" class="inbox outbox-section" aria-labelledby="detail-outbox-title">
      <header class="inbox-head">
        <div>
          <p class="eyebrow">SENT MESSAGES</p>
          <h2 id="detail-outbox-title" class="section-title">发信箱</h2>
          <p class="faint">此号码发出的短信（含用户发送与失败记录，失败不占配额）</p>
        </div>
      </header>
      <OutboxList endpoint="/admin/sms/outbox" admin
        :params="{ number_id: detail.id }" :revision="outboxRevision" />
    </section>

    <RenewDialog
      v-model="showRenew"
      :number-id="detail?.id ?? null"
      :phone-display="detail?.phone_display ?? ''"
      :country-code="detail?.country_code ?? ''"
      :expire-at="detail?.expire_at ?? null"
      @paid="refreshAfterRenew"
    />
    <SendSmsDialog
      v-model="showSendSms"
      :number-id="detail?.id ?? null"
      :phone-display="detail ? formatPhone(detail.phone_number, detail.phone_display) : ''"
      :quota="dialQuota"
      @sent="onSent"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { useDialog, useMessage } from '@/feedback'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import AppNumber from '@/components/AppNumber.vue'
import AppSwitch from '@/components/AppSwitch.vue'
import CopyButton from '@/components/CopyButton.vue'
import DaysLeft from '@/components/DaysLeft.vue'
import DeskState from '@/components/admin/DeskState.vue'
import NumberVisibility from '@/components/admin/NumberVisibility.vue'
import Icon from '@/components/Icon.vue'
import RefreshButton from '@/components/RefreshButton.vue'
import RenewDialog from '@/components/RenewDialog.vue'
import SendSmsDialog from '@/components/SendSmsDialog.vue'
import OutboxList from '@/components/OutboxList.vue'
import SmsList from '@/components/SmsList.vue'
import StatusTag from '@/components/StatusTag.vue'
import ProviderBadge from '@/components/admin/ProviderBadge.vue'
import { useProviders } from '@/composables/useProviders'
import { apiGet, apiPatch, apiPost, ApiError } from '@/api/client'
import type { AdminNumber, AdminNumberDetail, AdminSms, AdminSmsResponse } from '@/api/types'
import { formatAmount, formatPhone } from '@/utils/format'
import { fullTime, shortTime } from '@/utils/time'
import { createVisibilityPoller } from '@/utils/polling'
import { dialExpiryInfo, isDialProvider, normalizeQuota, quotaText, quotaTone } from '@/utils/dial'

const route = useRoute()
const message = useMessage()
const dialog = useDialog()
const id = Number(route.params.id)
const providerState = useProviders()
const detail = ref<AdminNumber | null>(null)
const full = ref<AdminNumberDetail | null>(null)
const items = ref<AdminSms[]>([])
const fetchedAt = ref<string | null>(null)
const infoError = ref('')
const smsError = ref('')
const loading = ref(true)
const polling = ref(false)
const toggling = ref(false)
const auto = ref(false)
const showRenew = ref(false)
const showSendSms = ref(false)
const outboxRevision = ref(0)
const isDial = computed(() => isDialProvider(detail.value?.provider))
const dialQuota = computed(() => normalizeQuota(detail.value?.sms_send_quota))
const dialExpiry = computed(() =>
  dialExpiryInfo(detail.value?.expire_at, Date.now(), detail.value?.days_left))
const adjustDays = ref(30)
const adjusting = ref(false)
const releasing = ref(false)
const smsQuery = ref('')
const filteredItems = computed(() => {
  const q = smsQuery.value.trim().toLowerCase()
  if (!q) return items.value
  return items.value.filter((item) => [item.sender, item.content, item.code]
    .some((v) => String(v ?? '').toLowerCase().includes(q)))
})
/** 服务期剩余进度：以 90 天为满格的粗略刻度，只用于视觉提示。 */
const serviceProgress = computed(() => {
  const days = detail.value?.days_left
  if (days === null || days === undefined) return null
  return Math.min(100, Math.max(0, (days / 90) * 100))
})
let poller: ReturnType<typeof createVisibilityPoller> | undefined
let alive = true
let loadingInFlight = false
let reloadAfter = false

function failure(reason: unknown) {
  return reason instanceof ApiError ? reason.message : '请稍后刷新重试。'
}

async function load() {
  if (loadingInFlight || toggling.value) return
  if (!Number.isInteger(id) || id < 1) {
    infoError.value = '号码编号无效，请从号码清单重新打开。'
    loading.value = false
    return
  }
  loadingInFlight = true
  loading.value = true
  const [sms, info] = await Promise.allSettled([
    apiGet<AdminSmsResponse>(`/admin/numbers/${id}/sms`, { limit: 200 }),
    apiGet<AdminNumberDetail>(`/admin/numbers/${id}`),
  ])
  if (!alive) return
  if (info.status === 'fulfilled') {
    full.value = info.value
    detail.value = info.value
  }
  if (sms.status === 'fulfilled') {
    detail.value = sms.value.number
    items.value = sms.value.items
    fetchedAt.value = sms.value.fetched_at
  }
  infoError.value = info.status === 'rejected' ? failure(info.reason) : ''
  smsError.value = sms.status === 'rejected' ? failure(sms.reason) : ''
  loadingInFlight = false
  loading.value = false
  if (reloadAfter) {
    reloadAfter = false
    await load()
  }
}

function refreshAfterRenew() {
  if (loadingInFlight || toggling.value || polling.value) reloadAfter = true
  else void load()
}
function onSent() { outboxRevision.value++; refreshAfterRenew() }

async function togglePublic(value: boolean, withUndo = true) {
  if (!detail.value || loading.value || toggling.value || polling.value) return
  const previous = detail.value
  // 乐观更新：先切 UI，失败回滚整份详情快照。
  detail.value = { ...detail.value, is_public: value }
  toggling.value = true
  try {
    const data = await apiPatch<AdminNumber>(`/admin/numbers/${id}`, { is_public: value })
    detail.value = data
    if (full.value) full.value = { ...full.value, ...data }
    const text = data.is_public ? '已公开到前台' : '已取消公开'
    if (withUndo) message.undo(text, () => togglePublic(previous.is_public, false))
    else message.success(text)
  } catch (err) {
    detail.value = previous
    message.error(err instanceof ApiError ? err.message : '无法修改公开状态')
  } finally {
    toggling.value = false
    if (reloadAfter) {
      reloadAfter = false
      void load()
    }
  }
}

async function poll() {
  if (!detail.value || polling.value || loading.value || toggling.value) return
  polling.value = true
  try {
    await apiPost(`/admin/numbers/${id}/sms/poll`)
    message.success('已标记为高频号码，请稍后刷新查看')
    reloadAfter = false
    await load()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '抓取失败')
  } finally {
    polling.value = false
    if (reloadAfter) {
      reloadAfter = false
      void load()
    }
  }
}

async function adjust() {
  if (!detail.value || adjusting.value || releasing.value || !adjustDays.value) return
  adjusting.value = true
  try {
    const data = await apiPost<AdminNumber>(`/admin/numbers/${id}/entitlement`, { days: adjustDays.value })
    detail.value = { ...detail.value, ...data }
    if (full.value) full.value = { ...full.value, ...data }
    message.success(adjustDays.value > 0 ? `已延长 ${adjustDays.value} 天` : `已缩短 ${Math.abs(adjustDays.value)} 天`)
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '调整使用期失败')
  } finally {
    adjusting.value = false
  }
}

function release() {
  if (!detail.value || adjusting.value || releasing.value) return
  dialog.warning({
    title: '收回这个号码？',
    content: `${formatPhone(detail.value.phone_number, detail.value.phone_display)} 会从当前用户的「我的工作台」移除，站点使用期同时清空；上游号码本身不受影响。`,
    positiveText: '收回号码',
    negativeText: '取消',
    onPositiveClick: async () => {
      releasing.value = true
      try {
        await apiPost(`/admin/numbers/${id}/release`)
        message.success('号码已收回')
        await load()
      } catch (err) {
        message.error(err instanceof ApiError ? err.message : '收回失败')
      } finally {
        releasing.value = false
      }
    },
  })
}

watch(auto, (on) => {
  poller?.stop()
  poller = undefined
  if (!on) return
  // 自动刷新只在标签页可见时计时；切回前台立刻读一次，避免最长 5 秒的旧数据。
  poller = createVisibilityPoller({
    intervalMs: 5000,
    tick: () => load(),
    onResume: () => load(),
  })
  poller.start()
})

onMounted(() => { void providerState.load(); void load() })
onUnmounted(() => { alive = false; poller?.stop(); poller = undefined })
</script>

<style scoped>
.number-detail {
  display: grid;
  gap: clamp(14px, 2.6vw, 26px);
  min-width: 0;
  container-type: inline-size;
  --detail-pad: clamp(14px, 2.6vw, 24px);
}
.return-link { justify-self: start; }
.number-sheet, .inbox { min-width: 0; }
.number-sheet {
  border: 1px solid var(--line);
  border-radius: var(--r-lg, 12px);
  background: var(--surface);
  overflow-wrap: anywhere;
}
.detail-head, .detail-access, .inbox-head, .inbox-preferences {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px 20px;
}
.detail-head, .detail-access { padding: var(--detail-pad); }
.detail-identity { min-width: 0; }
.number-title {
  font-size: clamp(24px, 4vw, 39px);
  line-height: 1.12;
  letter-spacing: -.045em;
  margin: 5px 0 9px;
}
.detail-actions, .status-line, .inbox-actions, .auto-refresh, .order-status {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 5px 9px;
  min-width: 0;
}
.detail-metadata {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  margin: 0;
  border-block: 1px solid var(--line);
}
.detail-metadata > div { min-width: 0; padding: 12px var(--detail-pad); }
.detail-metadata > div + div { border-left: 1px solid var(--line); }
.detail-metadata dt { color: var(--ink-3); font-size: var(--fs-12, 12px); margin-bottom: 4px; }
.detail-metadata dd { margin: 0; }
.detail-metadata .secondary { margin-top: 3px; }
.detail-metadata .order-status { margin-top: 4px; }
.secondary, .detail-access p, .inbox-head .faint, .inbox-preferences {
  font-size: var(--fs-13, 13px);
}
.detail-access p { margin-top: 3px; }
.entitlement { border-bottom: 1px solid var(--line); padding: var(--detail-pad); display: grid; gap: 10px; }
.entitlement-head { display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between; gap: 8px 16px; }
.entitlement-title { font-size: var(--fs-16, 16px); margin: 2px 0 3px; }
.entitlement-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
.entitlement-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px 16px; margin: 0; }
.entitlement-grid > div { min-width: 0; display: grid; gap: 3px; align-content: start; }
.entitlement-grid dt { color: var(--ink-3); font-size: var(--fs-12, 12px); }
.entitlement-grid dd { margin: 0; font-size: var(--fs-13, 13px); }
.public-url a { color: var(--acc); text-decoration: underline; text-underline-offset: 3px; }
.public-url svg { display: inline-block; vertical-align: middle; }
.inbox { display: grid; gap: 12px; }
.inbox-head h2 { margin: 2px 0 4px; }
.inbox-preferences { border-block: 1px solid var(--line); padding: 7px 0; }
.auto-refresh { min-height: var(--touch); }
.service-progress { margin-top: 6px; }
.progress-track { display: block; height: 6px; border-radius: 3px; background: var(--muted-surface); overflow: hidden; }
.progress-fill { display: block; height: 100%; border-radius: 3px; background: var(--ok); transition: width var(--dur-3, .3s) var(--ease-out, ease); }
.progress-fill.warn { background: var(--warn); }
.progress-fill.bad { background: var(--bad); }
.inbox-search { display: flex; align-items: center; flex-wrap: wrap; gap: 6px 12px; }
.inbox-search > :first-child { flex: 0 1 320px; min-width: 0; }
.inbox-search p { font-size: var(--fs-12, 12px); }
.poll-error { overflow-wrap: anywhere; }
.poll-error svg { flex-shrink: 0; }
.sms-error { background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-lg, 12px); }

@container (max-width: 760px) {
  .entitlement-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@container (max-width: 620px) {
  .detail-metadata { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .detail-metadata > div:nth-child(odd) { border-left: 0; }
  .detail-metadata > div:nth-child(n + 3) { border-top: 1px solid var(--line); }
}

@media (pointer: coarse) {
  :is(.detail-actions, .inbox-actions) .btn, .return-link { min-height: 44px; }
}
</style>

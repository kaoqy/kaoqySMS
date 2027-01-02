<template>
  <!-- @vue-generic {import('@/api/siteTypes').SiteNumber} -->
  <DeskList path="/site/my/numbers" :label="inbox ? '收件号码' : '我的号码'" :revision="revision" @fail="emit('fail', $event)">
    <template #toolbar="{ busy, reload }">
      <div class="sd-toolbar">
        <div>
          <p class="eyebrow accent">{{ inbox ? 'SMS INBOX' : 'ASSIGNED LINES' }}</p>
          <h2 class="section-title">{{ inbox ? '选择收件号码' : '我的号码' }}</h2>
          <p class="sd-note">{{ inbox ? '每个号码有独立收件箱，只显示归属期间收到的短信。' : '只有你登录后才能在这里查看完整号码和私有短信。' }}</p>
        </div>
        <AppButton size="sm" variant="outline" :loading="busy" @click="reload">
          <template #icon><Icon name="refresh" :size="15" /></template>刷新号码
        </AppButton>
      </div>
    </template>
    <template #default="{ items }">
      <div class="card sd-ledger private-lines">
        <div class="sd-ledger-head" aria-hidden="true"><span>号码 / 国家 / 地区</span><span>使用期（本机时间）</span><span>短信数</span><span>操作</span></div>
        <ul role="list">
          <li v-for="line in items" :key="line.id" class="sd-ledger-row">
            <div class="sd-cell sd-primary-cell">
              <div class="sd-identity">
                <span class="sd-signal mono"><Icon name="phone" :size="15" />{{ line.country_code || '—' }}</span>
                <div>
                  <strong class="sd-name mono">{{ formatPhone(line.phone_number, line.phone_display) }}</strong>
                  <span class="line-state" :class="{ warn: line.expiring_soon || !line.entitlement_active }">{{ !line.entitlement_active ? '使用期已结束' : line.expiring_soon ? '即将到期' : '正常使用中' }}</span>
                  <p v-if="line.label" class="sd-note">{{ line.label }}</p>
                  <StatusTag v-if="line.status !== 'active' && line.status !== 'expired'" :status="line.status" />
                </div>
              </div>
            </div>
            <div class="sd-cell">
              <span class="sd-cell-label">使用期（本机时间）</span>
              <DaysLeft :days-left="line.days_left" :expire-at="line.expire_at" :remaining-seconds="line.remaining_seconds"
                :expired="line.expired || !line.entitlement_active" :expiring-soon="line.expiring_soon" />
              <time v-if="line.expire_at" class="sd-note mono" :datetime="line.expire_at">{{ dateTime(line.expire_at, 'upstream') }}</time>
              <span v-else class="sd-note">长期有效</span>
            </div>
            <div class="sd-cell sms-cell"><span class="sd-cell-label">短信数</span><span class="sms-count"><strong class="mono">{{ formatInt(line.sms_count) }}</strong> 条</span></div>
            <div class="sd-cell sd-actions">
              <CopyButton v-if="!inbox" :text="line.phone_number" label="复制号码" />
              <AppButton variant="outline" size="sm" aria-haspopup="dialog"
                :aria-label="`查看 ${formatPhone(line.phone_number, line.phone_display)} 的短信`" @click="emit('open', line)">
                <template #icon><Icon name="inbox" :size="15" /></template>查看短信
              </AppButton>
              <AppButton v-if="canShowSendEntry(line) && line.entitlement_active" variant="outline" size="sm" aria-haspopup="dialog"
                :aria-label="`从 ${formatPhone(line.phone_number, line.phone_display)} 发送短信`" @click="sendTarget = line">
                <template #icon><Icon name="send" :size="15" /></template>发短信
              </AppButton>
              <AppButton v-if="!inbox && line.renewable" variant="ghost" size="sm" aria-haspopup="dialog"
                :aria-label="`续期 ${formatPhone(line.phone_number, line.phone_display)}`" @click="renewTarget = line">
                <template #icon><Icon name="sync" :size="15" /></template>续期
              </AppButton>
            </div>
            <p v-if="line.service_state === 'ended'" class="line-alert" role="status">
              <Icon name="alert" :size="15" />
              <span>号码的运营商服务已结束，管理员正在处理。你的使用期不受影响，可先查看已入库短信。</span>
            </p>
            <p v-else-if="!line.entitlement_active" class="line-alert" role="status">
              <Icon name="clock" :size="15" />
              <span>本站使用期已结束。续期后可继续查看收件箱；新的续期不会改变运营商服务期。</span>
            </p>
          </li>
        </ul>
      </div>
    </template>
    <template #empty>
      <EmptyState :icon="inbox ? 'inbox' : 'phone'" title="还没有私有号码" hint="兑换成功后，可在这里查看完整号码和归属期间收到的短信。">
        <template #action><RouterLink :to="{ name: 'siteShop' }" class="btn btn-outline btn-sm">前往号码兑换<Icon name="arrowRight" :size="15" /></RouterLink></template>
      </EmptyState>
    </template>
  </DeskList>
  <RenewEntitlementDialog :number="renewTarget" @close="renewTarget = null" @renewed="onRenewed" />
  <SendSmsDialog :model-value="sendTarget !== null"
    :endpoint="sendTarget ? `/site/my/numbers/${sendTarget.id}/sms/send` : ''"
    :phone-display="sendTarget ? formatPhone(sendTarget.phone_number, sendTarget.phone_display) : ''"
    :quota="normalizeQuota(sendTarget?.sms_send_quota)"
    @update:model-value="sendTarget = null" @sent="onSent" />
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { RouterLink } from 'vue-router'
import AppButton from '@/components/AppButton.vue'
import CopyButton from '@/components/CopyButton.vue'
import DaysLeft from '@/components/DaysLeft.vue'
import EmptyState from '@/components/EmptyState.vue'
import Icon from '@/components/Icon.vue'
import StatusTag from '@/components/StatusTag.vue'
import DeskList from './DeskList.vue'
import RenewEntitlementDialog from './RenewEntitlementDialog.vue'
import SendSmsDialog from '@/components/SendSmsDialog.vue'
import { canShowSendEntry } from '@/utils/outbox'
import { normalizeQuota } from '@/utils/dial'
import { useSiteAuthStore } from '@/stores/siteAuth'
import type { SiteNumber } from '@/api/siteTypes'
import { formatInt, formatPhone } from '@/utils/format'
import { dateTime } from '@/utils/time'

defineProps<{ inbox: boolean }>()
const emit = defineEmits<{ open: [number: SiteNumber]; fail: [error: unknown] }>()
const renewTarget = ref<SiteNumber | null>(null)
const sendTarget = ref<SiteNumber | null>(null)
const revision = ref(0)

function onRenewed() {
  revision.value++
}
function onSent() {
  revision.value++
  void useSiteAuthStore().me(true)
}
</script>

<style scoped>
.private-lines { --sd-columns: minmax(0, 1.25fr) minmax(0, .9fr) minmax(0, .45fr) minmax(240px, 1fr); overflow: hidden; }
.private-lines .sd-ledger-head span:last-child { text-align: end; }
.private-lines .sd-name { font-size: clamp(1.08rem, 2vw, 1.35rem); letter-spacing: -.03em; overflow-wrap: anywhere; }
.private-lines .sd-signal { width: 52px; min-height: 52px; border-radius: 14px; font-weight: 720; }
.line-state { display: inline-flex; width: max-content; max-width: 100%; margin-top: 5px; padding: 2px 8px; border-radius: var(--r-full); color: var(--ok); background: var(--ok-soft); font-size: var(--fs-11); font-weight: 700; }
.line-state.warn { color: var(--warn); background: var(--warn-soft); }
.sms-count { display: inline-flex; align-items: baseline; gap: 4px; color: var(--ink-2); }
.sms-count strong { color: var(--ink-1); font-size: var(--fs-20); }
.line-alert { grid-column: 1 / -1; display: flex; align-items: flex-start; gap: 7px; color: var(--warn); font-size: var(--fs-12); line-height: var(--lh-snug); }
.line-alert > svg { flex: none; margin-top: 2px; }
@container (max-width: 690px) {
  .private-lines { border: 0; background: transparent; box-shadow: none; overflow: visible; }
  .private-lines ul { display: grid; gap: 8px; }
  .private-lines .sd-ledger-row {
    grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 9px 10px; padding: 11px 12px;
    border: 1px solid var(--line); border-radius: 18px; background:
      radial-gradient(340px 150px at 100% -25%, var(--acc-soft), transparent 62%), var(--surface);
    box-shadow: var(--sh-1);
  }
  .private-lines .sd-primary-cell { padding-bottom: 8px; border-bottom: 1px solid var(--line); }
  .private-lines .sd-identity { align-items: flex-start; }
  .private-lines .sd-actions {
    display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px;
    border-top: 1px solid var(--line); padding-top: 8px !important;
  }
  .private-lines .sd-actions > * { width: 100%; min-height: 40px; justify-content: center; }
  .private-lines .sd-cell-label { font-weight: 650; }
}
@container (max-width: 430px) {
  .private-lines .sd-ledger-row { padding: 10px 11px; border-radius: 14px; }
  .private-lines .sd-signal { width: 40px; min-height: 40px; border-radius: 11px; }
  .private-lines .sd-name { font-size: 1.05rem; }
  .private-lines .sd-actions { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .private-lines .sd-actions > :last-child:nth-child(3) { grid-column: 1 / -1; }
}
</style>

<template>
  <!-- @vue-generic {import('@/api/siteTypes').SiteNumber} -->
  <DeskList path="/site/my/numbers" :label="inbox ? '收件号码' : '我的号码'" @fail="emit('fail', $event)">
    <template #toolbar="{ busy, reload }">
      <div class="sd-toolbar">
        <div>
          <p class="eyebrow accent">{{ inbox ? 'SMS INBOX' : 'ASSIGNED LINES' }}</p>
          <h2 class="section-title">{{ inbox ? '选择收件号码' : '我的号码' }}</h2>
          <p class="sd-note">{{ inbox ? '每个号码有独立收件箱，只显示归属期间收到的短信。' : '只有你登录后才能在这里查看完整号码和私人短信。' }}</p>
        </div>
        <AppButton size="sm" variant="outline" :loading="busy" @click="reload">
          <template #icon><Icon name="refresh" :size="15" /></template>刷新号码
        </AppButton>
      </div>
    </template>
    <template #default="{ items }">
      <div class="card sd-ledger private-lines">
        <div class="sd-ledger-head" aria-hidden="true"><span>号码 / 地区</span><span>有效期（本机时间）</span><span>短信数</span><span>操作</span></div>
        <ul role="list">
          <li v-for="line in items" :key="line.id" class="sd-ledger-row">
            <div class="sd-cell sd-primary-cell">
              <div class="sd-identity">
                <span class="sd-signal mono"><Icon name="phone" :size="15" />{{ line.country_code || '—' }}</span>
                <div>
                  <strong class="sd-name mono">{{ formatPhone(line.phone_number, line.phone_display) }}</strong>
                  <p v-if="line.label" class="sd-note">{{ line.label }}</p>
                  <StatusTag v-if="line.status !== 'active' && line.status !== 'expired'" :status="line.status" />
                </div>
              </div>
            </div>
            <div class="sd-cell">
              <span class="sd-cell-label">有效期（本机时间）</span>
              <DaysLeft :days-left="line.days_left" :expire-at="line.expire_at" :remaining-seconds="line.remaining_seconds"
                :expired="line.expired || line.status === 'expired'" :expiring-soon="line.expiring_soon" />
              <time v-if="line.expire_at" class="sd-note mono" :datetime="line.expire_at">{{ dateTime(line.expire_at, 'upstream') }}</time>
            </div>
            <div class="sd-cell"><span class="sd-cell-label">短信数</span><span><strong class="mono">{{ formatInt(line.sms_count) }}</strong> 条</span></div>
            <div class="sd-cell sd-actions">
              <CopyButton v-if="!inbox" :text="line.phone_number" label="复制号码" />
              <AppButton variant="outline" size="sm" aria-haspopup="dialog"
                :aria-label="`查看 ${formatPhone(line.phone_number, line.phone_display)} 的短信`" @click="emit('open', line)">
                <template #icon><Icon name="inbox" :size="15" /></template>查看短信
              </AppButton>
            </div>
          </li>
        </ul>
      </div>
    </template>
    <template #empty>
      <EmptyState :icon="inbox ? 'inbox' : 'phone'" title="还没有私人号码" hint="兑换成功后，可在这里查看完整号码和归属期间收到的短信。">
        <template #action><RouterLink :to="{ name: 'siteShop' }" class="btn btn-outline btn-sm">前往号码兑换<Icon name="arrowRight" :size="15" /></RouterLink></template>
      </EmptyState>
    </template>
  </DeskList>
</template>

<script setup lang="ts">
import { RouterLink } from 'vue-router'
import AppButton from '@/components/AppButton.vue'
import CopyButton from '@/components/CopyButton.vue'
import DaysLeft from '@/components/DaysLeft.vue'
import EmptyState from '@/components/EmptyState.vue'
import Icon from '@/components/Icon.vue'
import StatusTag from '@/components/StatusTag.vue'
import DeskList from './DeskList.vue'
import type { SiteNumber } from '@/api/siteTypes'
import { formatInt, formatPhone } from '@/utils/format'
import { dateTime } from '@/utils/time'

defineProps<{ inbox: boolean }>()
const emit = defineEmits<{ open: [number: SiteNumber]; fail: [error: unknown] }>()
</script>

<style scoped>
.private-lines { --sd-columns: minmax(0, 1.2fr) minmax(0, .91fr) minmax(0, .5fr) minmax(200px, 1fr); }
.private-lines .sd-ledger-head span:last-child { text-align: end; }
</style>

<template>
  <div class="card sd-ledger redemption-lines">
    <div class="sd-ledger-head" aria-hidden="true"><span>{{ admin ? '兑换单 / 用户' : '兑换单号' }}</span><span>号码（脱敏）</span><span>兑换码（脱敏）</span><span>时间（本机时区）</span></div>
    <ul role="list">
      <li v-for="row in items" :key="row.id" class="sd-ledger-row">
        <div class="sd-cell sd-primary-cell">
          <span class="sd-cell-label">兑换单号</span>
          <strong class="sd-name mono">{{ row.order_no }}</strong>
          <span class="pill" :class="row.kind === 'renew' ? 'info' : 'mute'">
            {{ row.kind === 'renew' ? `续期 +${row.days ?? '—'} 天` : '首次兑换' }}
          </span>
          <span v-if="admin && 'username' in row" class="sd-note">用户：{{ row.username }}</span>
        </div>
        <div class="sd-cell"><span class="sd-cell-label">号码（脱敏）</span><span class="mono">{{ formatPhone(row.phone_masked ?? '') || '—' }}</span></div>
        <div class="sd-cell"><span class="sd-cell-label">兑换码（脱敏）</span><span class="mono">{{ row.code_masked || '—' }}</span></div>
        <div class="sd-cell redemption-dates">
          <span class="sd-cell-label">时间（本机时区）</span>
          <span>兑换 <time v-if="row.created_at" class="mono" :datetime="row.created_at">{{ dateTime(row.created_at) }}</time><span v-else>—</span></span>
          <span class="sd-note">使用期至 <time v-if="row.expire_at" class="mono" :datetime="row.expire_at">{{ dateTime(row.expire_at, 'upstream') }}</time><span v-else>长期</span></span>
        </div>
      </li>
    </ul>
  </div>
</template>

<script setup lang="ts">
import type { SiteOrder, SiteRedemption } from '@/api/siteTypes'
import { formatPhone } from '@/utils/format'
import { dateTime } from '@/utils/time'

defineProps<{ items: (SiteRedemption | SiteOrder)[]; admin?: boolean }>()
</script>

<style scoped>
.redemption-lines { --sd-columns: minmax(0, 1.35fr) minmax(0, 1.03fr) minmax(0, .9fr) minmax(0, 1.45fr); }
@container (max-width: 690px) { .redemption-dates { grid-column: 1 / -1; } }
</style>

<template>
  <div class="numbers">
    <div class="toolbar">
      <div class="toolbar-left">
        <div class="pills" role="group" aria-label="按状态筛选号码">
          <button
            v-for="f in NUMBER_STATUS_FILTERS"
            :key="f.value"
            type="button"
            class="pill-btn"
            :class="{ active: status === f.value }"
            :aria-pressed="status === f.value"
            @click="setStatus(f.value)"
          >
            {{ f.label }}
          </button>
        </div>
        <label class="pub-filter">
          <AppSwitch
            v-model="publicOnly"
            size="sm"
            ariaLabel="仅看公开号码"
            @update:model-value="load"
          />
          <span>仅看公开</span>
        </label>
      </div>
      <div class="toolbar-right">
        <span class="faint total">共 <strong class="mono">{{ total }}</strong> 个</span>
        <AppButton size="sm" variant="ghost" :loading="loading" @click="load">
          <template #icon><Icon name="refresh" :size="14" /></template>
          刷新
        </AppButton>
      </div>
    </div>

    <div v-if="error" class="notice bad" role="alert">
      <Icon name="alert" :size="15" />
      <span>{{ error }}</span>
      <button type="button" class="btn btn-sm btn-outline" @click="load">重试</button>
    </div>

    <div v-if="loading && numbers.length === 0" class="grid" aria-busy="true">
      <div v-for="i in 6" :key="i" class="card num">
        <div class="sk" style="height: 12px; width: 70px" />
        <div class="sk" style="height: 24px; width: 65%; margin-top: 14px" />
        <div class="sk" style="height: 12px; width: 100%; margin-top: 12px" />
        <div class="sk" style="height: 32px; width: 100%; margin-top: 14px" />
      </div>
    </div>

    <EmptyState
      v-else-if="numbers.length === 0"
      icon="phone"
      title="还没有号码"
      hint="去「选号下单」买一个号码，点「已完成支付」后就会出现在这里。"
    >
      <template #action>
        <RouterLink to="/admin/orders/new" class="btn btn-primary btn-sm">去选号下单</RouterLink>
      </template>
    </EmptyState>

    <div v-else class="grid">
      <article v-for="n in numbers" :key="n.id" class="card num fade-up" :class="{ warn: n.expiring_soon }">
        <header class="num-head">
          <div class="chips">
            <span class="chip mono cc">{{ n.country_code }}</span>
            <span v-if="n.label" class="chip">{{ n.label }}</span>
          </div>
          <StatusTag :status="n.status" />
        </header>

        <div class="phone mono">{{ n.phone_display }}</div>

        <div class="life">
          <DaysLeft
            :days-left="n.days_left"
            :expire-at="n.expire_at"
            :expiring-soon="n.expiring_soon"
          />
          <span class="faint life-when">
            {{ n.expire_at ? `${shortTime(n.expire_at)} 到期` : '到期时间未知' }}
          </span>
        </div>

        <div class="meta">
          <span>账号 #{{ n.account_id }}</span>
          <span class="sep" aria-hidden="true">·</span>
          <span>短信 <strong class="mono">{{ n.sms_count }}</strong></span>
          <span class="sep" aria-hidden="true">·</span>
          <span>{{ n.last_sms_at ? relativeTime(n.last_sms_at) : '暂无短信' }}</span>
        </div>

        <div v-if="n.last_error" class="notice bad tiny">
          <Icon name="alert" :size="13" />
          <span>{{ n.last_error }}</span>
        </div>

        <footer class="num-foot">
          <label class="pub">
            <AppSwitch
              :model-value="n.is_public"
              size="sm"
              ariaLabel="公开到前台"
              @update:model-value="(v: boolean) => toggle(n, v)"
            />
            <span :class="{ on: n.is_public }">{{ n.is_public ? '公开中' : '未公开' }}</span>
          </label>
          <div class="num-actions">
            <AppButton
              size="sm"
              variant="primary"
              :disabled="!n.renewable"
              :title="n.renewable ? '为该号码续费，延长有效期' : '只有生效中的号码可以续费'"
              :aria-label="`续费 ${n.phone_display}`"
              @click="openRenew(n)"
            >
              <template #icon><Icon name="sync" :size="14" /></template>
              续费
            </AppButton>
            <RouterLink :to="`/admin/numbers/${n.id}`" class="btn btn-outline btn-sm">
              看短信
            </RouterLink>
            <CopyButton :text="n.phone_display" label="复制" />
            <a
              v-if="n.is_public"
              class="btn btn-ghost btn-sm"
              :href="`/n/${n.public_slug}`"
              target="_blank"
              rel="noopener"
            >
              前台
            </a>
          </div>
        </footer>
      </article>
    </div>

    <RenewDialog
      v-model="showRenew"
      :number-id="renewTarget?.id ?? null"
      :phone-display="renewTarget?.phone_display ?? ''"
      :country-code="renewTarget?.country_code ?? ''"
      @paid="load"
    />
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { useMessage } from 'naive-ui'
import AppButton from '@/components/AppButton.vue'
import AppSwitch from '@/components/AppSwitch.vue'
import CopyButton from '@/components/CopyButton.vue'
import DaysLeft from '@/components/DaysLeft.vue'
import EmptyState from '@/components/EmptyState.vue'
import Icon from '@/components/Icon.vue'
import RenewDialog from '@/components/RenewDialog.vue'
import StatusTag from '@/components/StatusTag.vue'
import { apiGet, apiPatch, ApiError } from '@/api/client'
import type { AdminNumber, Paged } from '@/api/types'
import { NUMBER_STATUS_FILTERS } from '@/utils/labels'
import { relativeTime, shortTime } from '@/utils/time'

const message = useMessage()

const numbers = ref<AdminNumber[]>([])
const total = ref(0)
const loading = ref(false)
const error = ref('')
const status = ref('')
const publicOnly = ref(false)
const toggling = ref<number | null>(null)

const showRenew = ref(false)
const renewTarget = ref<AdminNumber | null>(null)

async function load() {
  if (loading.value) return
  loading.value = true
  error.value = ''
  try {
    const data = await apiGet<Paged<AdminNumber>>('/admin/numbers', {
      page: 1,
      size: 100,
      status: status.value || undefined,
      public: publicOnly.value ? true : undefined,
    })
    numbers.value = data.items
    total.value = data.total
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : '加载号码失败'
  } finally {
    loading.value = false
  }
}

function setStatus(v: string) {
  status.value = v
  void load()
}

async function toggle(n: AdminNumber, value: boolean) {
  if (toggling.value !== null) return
  toggling.value = n.id
  try {
    const data = await apiPatch<AdminNumber>(`/admin/numbers/${n.id}`, { is_public: value })
    n.is_public = data.is_public
    message.success(value ? '已公开到前台' : '已取消公开')
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '操作失败')
  } finally {
    toggling.value = null
  }
}

function openRenew(n: AdminNumber) {
  renewTarget.value = n
  showRenew.value = true
}

onMounted(load)
</script>

<style scoped>
.numbers {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
}

.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-3);
  flex-wrap: wrap;
}

.toolbar-left {
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  flex-wrap: wrap;
}

.toolbar-right {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
}

.total {
  font-size: var(--fs-11);
}

.total strong {
  color: var(--ink-1);
  font-size: var(--fs-12);
}

.pills {
  display: flex;
  align-items: center;
  gap: 3px;
  padding: 3px;
  border-radius: var(--r-full);
  background: var(--glass-bg-2);
  border: 1px solid var(--line);
  overflow-x: auto;
  max-width: 100%;
}

.pill-btn {
  height: 26px;
  padding: 0 11px;
  border: 0;
  border-radius: var(--r-full);
  background: transparent;
  color: var(--ink-2);
  font-family: inherit;
  font-size: var(--fs-12);
  font-weight: var(--fw-medium);
  cursor: pointer;
  white-space: nowrap;
  transition:
    background var(--t),
    color var(--t);
}

.pill-btn:hover {
  color: var(--ink-1);
}

.pill-btn.active {
  background: var(--acc-soft);
  color: var(--acc);
  font-weight: var(--fw-semibold);
}

.pub-filter {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-size: var(--fs-12);
  color: var(--ink-2);
  cursor: pointer;
  user-select: none;
}

.grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: var(--sp-3);
}

@media (min-width: 720px) {
  .grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (min-width: 1200px) {
  .grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

.num {
  display: flex;
  flex-direction: column;
  gap: var(--sp-2);
  padding: var(--sp-4);
  transition: border-color var(--t);
}

.num:hover {
  border-color: var(--acc-line);
}

.num.warn {
  border-color: color-mix(in srgb, var(--warn) 30%, transparent);
}

.num-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-2);
}

.chips {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  min-width: 0;
}

.cc {
  letter-spacing: 0.08em;
  color: var(--acc);
  border-color: var(--acc-line);
  background: var(--acc-soft);
}

.phone {
  font-size: var(--fs-21);
  font-weight: var(--fw-bold);
  letter-spacing: 0.02em;
  line-height: 1.15;
  word-break: break-all;
  color: var(--ink-1);
}

.life {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  flex-wrap: wrap;
  padding-bottom: var(--sp-2);
  border-bottom: 1px dashed var(--line);
}

.life-when {
  font-size: var(--fs-11);
  margin-left: auto;
}

.meta {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  font-size: var(--fs-11);
  color: var(--ink-3);
}

.meta strong {
  color: var(--ink-2);
}

.sep {
  opacity: 0.5;
}

.notice.tiny {
  padding: 7px 10px;
  font-size: var(--fs-11);
  gap: 6px;
}

.num-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-2);
  flex-wrap: wrap;
  margin-top: auto;
  padding-top: var(--sp-1);
}

.pub {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  font-size: var(--fs-11);
  color: var(--ink-3);
  cursor: pointer;
  user-select: none;
}

.pub .on {
  color: var(--ok);
  font-weight: var(--fw-semibold);
}

.num-actions {
  display: flex;
  align-items: center;
  gap: var(--sp-1);
  flex-wrap: wrap;
}
</style>

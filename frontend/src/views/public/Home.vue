<template>
  <div class="home">
    <section class="hero">
      <span class="eyebrow">
        <span class="pulse-dot" aria-hidden="true" />
        在线接码 · 免登录
      </span>
      <h1>公开号码墙</h1>
      <p class="lede">
        挑一个号码，实时查看收到的短信验证码。号码由管理员公开，验证码可直接点击复制。
      </p>

      <div class="hero-stats">
        <div class="stat">
          <strong class="mono">{{ numbers.length }}</strong>
          <span>可用号码</span>
        </div>
        <div class="divider-v" aria-hidden="true" />
        <div class="stat">
          <strong class="mono">{{ totalSms }}</strong>
          <span>累计短信</span>
        </div>
        <div class="divider-v" aria-hidden="true" />
        <div class="stat">
          <strong class="mono small-value">{{ updatedLabel }}</strong>
          <span>最近更新</span>
        </div>
      </div>
    </section>

    <div class="toolbar">
      <div class="toolbar-left">
        <span class="count">
          共 <strong class="mono">{{ filtered.length }}</strong> 个号码
        </span>
      </div>
      <div class="toolbar-right">
        <AppInput
          v-model="query"
          icon="search"
          size="sm"
          placeholder="搜索号码 / 标签 / 国家"
          aria-label="搜索号码"
          class="search"
        />
        <RefreshButton :cooldown-seconds="5" :loading="loading" @refresh="load" />
      </div>
    </div>

    <div v-if="error" class="notice bad" role="alert">
      <Icon name="alert" :size="15" />
      <span>{{ error }}</span>
      <button type="button" class="btn btn-sm btn-outline retry" @click="load">重试</button>
    </div>

    <div v-if="loading && numbers.length === 0" class="grid" aria-busy="true" aria-label="加载中">
      <div v-for="i in 6" :key="i" class="card num-card">
        <div class="sk" style="height: 12px; width: 80px" />
        <div class="sk" style="height: 26px; width: 68%; margin-top: 16px" />
        <div class="sk" style="height: 12px; width: 100%; margin-top: 14px" />
        <div class="sk" style="height: 44px; width: 100%; margin-top: 16px" />
      </div>
    </div>

    <EmptyState
      v-else-if="numbers.length === 0"
      icon="inbox"
      title="还没有公开号码"
      hint="管理员在后台把号码设为「公开」后，就会出现在这里。可以先喝口水等等。"
    >
      <template #action>
        <a class="btn btn-outline btn-sm" href="/admin/login">进入管理后台</a>
      </template>
    </EmptyState>

    <EmptyState
      v-else-if="filtered.length === 0"
      icon="search"
      title="没有匹配的号码"
      :hint="`没有找到包含「${query}」的号码，换个关键词试试。`"
    >
      <template #action>
        <button type="button" class="btn btn-outline btn-sm" @click="query = ''">清除搜索</button>
      </template>
    </EmptyState>

    <div v-else class="grid">
      <article
        v-for="n in filtered"
        :key="n.slug"
        class="card num-card card-hover fade-up"
        @click="open(n.slug)"
      >
        <header class="card-head">
          <div class="chips">
            <span class="chip mono cc">{{ n.country_code }}</span>
            <span v-if="n.label" class="chip">{{ n.label }}</span>
          </div>
          <span v-if="isFresh(n.last_sms_at)" class="fresh">
            <span class="pulse-dot" aria-hidden="true" />
            活跃
          </span>
        </header>

        <div class="phone mono">{{ n.phone_display }}</div>

        <div class="metrics">
          <span class="metric">
            <Icon name="message" :size="13" />
            <strong class="mono">{{ n.sms_count }}</strong>
            条短信
          </span>
          <span class="metric">
            <Icon name="clock" :size="13" />
            {{ n.last_sms_at ? relativeTime(n.last_sms_at) : '暂无短信' }}
          </span>
        </div>

        <div class="days">
          <RingGauge :value="daysProgress(n)" :size="44" :stroke="4" :tone="daysTone(n)">
            <span class="ring-num mono">{{ n.days_left ?? '∞' }}</span>
          </RingGauge>
          <div class="days-txt">
            <span class="days-label">{{ n.days_left === null ? '长期有效' : `剩余 ${n.days_left} 天` }}</span>
            <span class="faint">{{ n.expire_at ? `${shortTime(n.expire_at)} 到期` : '未设置到期时间' }}</span>
          </div>
        </div>

        <footer class="card-foot">
          <CopyButton :text="n.phone_display" label="复制号码" />
          <RouterLink :to="`/n/${n.slug}`" class="go">
            查看短信
            <Icon name="arrowRight" :size="14" />
          </RouterLink>
        </footer>
      </article>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import AppInput from '@/components/AppInput.vue'
import CopyButton from '@/components/CopyButton.vue'
import EmptyState from '@/components/EmptyState.vue'
import Icon from '@/components/Icon.vue'
import RefreshButton from '@/components/RefreshButton.vue'
import RingGauge from '@/components/RingGauge.vue'
import { apiGet, ApiError } from '@/api/client'
import type { PublicNumber, PublicNumbersResponse } from '@/api/types'
import type { Tone } from '@/utils/labels'
import { relativeTime, shortTime } from '@/utils/time'

const router = useRouter()

const numbers = ref<PublicNumber[]>([])
const updatedAt = ref<string | null>(null)
const loading = ref(false)
const error = ref('')
const query = ref('')

const filtered = computed(() => {
  const q = query.value.trim().toLowerCase()
  if (!q) return numbers.value
  return numbers.value.filter((n) => {
    return (
      n.phone_display.toLowerCase().includes(q) ||
      n.phone_number.toLowerCase().includes(q) ||
      (n.label ?? '').toLowerCase().includes(q) ||
      n.country_code.toLowerCase().includes(q)
    )
  })
})

const totalSms = computed(() => numbers.value.reduce((sum, n) => sum + n.sms_count, 0))
const updatedLabel = computed(() => (updatedAt.value ? relativeTime(updatedAt.value) : '--'))

function isFresh(iso: string | null): boolean {
  if (!iso) return false
  const t = new Date(iso).getTime()
  return !Number.isNaN(t) && Date.now() - t < 10 * 60 * 1000
}

function daysProgress(n: PublicNumber): number {
  if (n.days_left === null) return 1
  return Math.min(1, Math.max(0.04, n.days_left / 30))
}

function daysTone(n: PublicNumber): Tone {
  if (n.days_left === null) return 'brand'
  if (n.days_left <= 3) return 'bad'
  if (n.days_left <= 7) return 'warn'
  return 'ok'
}

function open(slug: string) {
  void router.push(`/n/${slug}`)
}

async function load() {
  if (loading.value) return
  loading.value = true
  error.value = ''
  try {
    const data = await apiGet<PublicNumbersResponse>('/public/numbers')
    numbers.value = data.items
    updatedAt.value = data.updated_at
  } catch (err) {
    error.value = err instanceof ApiError ? `加载失败：${err.message}` : '加载失败，请稍后重试'
  } finally {
    loading.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.home {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

/* ---------- hero ---------- */

.hero {
  padding: clamp(6px, 2vw, 18px) 0 4px;
  max-width: 660px;
}

.eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 11.5px;
  font-weight: 600;
  letter-spacing: 0.06em;
  color: var(--text-dim);
  text-transform: uppercase;
}

.hero h1 {
  margin-top: 12px;
  font-size: clamp(30px, 5vw, 44px);
  font-weight: 700;
  letter-spacing: -0.035em;
  line-height: 1.05;
  background: linear-gradient(120deg, var(--text) 30%, var(--brand) 100%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}

.lede {
  margin-top: 12px;
  font-size: 14px;
  line-height: 1.7;
  color: var(--text-dim);
  max-width: 520px;
}

.hero-stats {
  display: flex;
  align-items: center;
  gap: 20px;
  margin-top: 22px;
}

.stat {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.stat strong {
  font-size: 21px;
  font-weight: 700;
  letter-spacing: -0.03em;
  line-height: 1.2;
}

.stat strong.small-value {
  font-size: 15px;
  letter-spacing: -0.01em;
  padding-top: 3px;
}

.stat span {
  font-size: 11px;
  color: var(--text-faint);
  letter-spacing: 0.02em;
}

.divider-v {
  width: 1px;
  height: 26px;
  background: var(--line);
}

/* ---------- toolbar ---------- */

.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
  padding: 4px 0 2px;
  border-top: 1px solid var(--line);
  padding-top: 16px;
}

.count {
  font-size: 12.5px;
  color: var(--text-faint);
}

.count strong {
  color: var(--text);
  font-size: 13.5px;
}

.toolbar-right {
  display: flex;
  align-items: center;
  gap: 8px;
}

.search {
  width: 240px;
}

.retry {
  margin-left: auto;
}

/* ---------- grid ---------- */

.grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 14px;
}

@media (min-width: 768px) {
  .grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (min-width: 1200px) {
  .grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

.num-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 16px;
  cursor: pointer;
  position: relative;
  overflow: hidden;
}

.num-card::after {
  content: '';
  position: absolute;
  inset: 0;
  border-radius: inherit;
  pointer-events: none;
  background: radial-gradient(120% 80% at 100% 0%, rgba(99, 102, 241, 0.1), transparent 60%);
  opacity: 0;
  transition: opacity var(--t);
}

.num-card:hover::after {
  opacity: 1;
}

.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.chips {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  flex-wrap: wrap;
}

.cc {
  letter-spacing: 0.08em;
  color: var(--brand);
  border-color: rgba(99, 102, 241, 0.28);
  background: var(--brand-soft);
}

.fresh {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 10.5px;
  font-weight: 600;
  letter-spacing: 0.04em;
  color: var(--ok);
  flex: none;
}

.phone {
  font-size: clamp(21px, 3.2vw, 26px);
  font-weight: 700;
  letter-spacing: 0.02em;
  line-height: 1.15;
  word-break: break-all;
}

.metrics {
  display: flex;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
  font-size: 11.5px;
  color: var(--text-faint);
}

.metric {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.metric strong {
  color: var(--text-dim);
  font-size: 12.5px;
}

.days {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 12px;
  border-radius: var(--r-md);
  background: var(--panel-2);
  border: 1px solid var(--line);
}

.ring-num {
  font-size: 12px;
  font-weight: 700;
  color: var(--text);
}

.days-txt {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
  line-height: 1.4;
}

.days-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-dim);
}

.days-txt .faint {
  font-size: 11px;
}

.card-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: auto;
  padding-top: 4px;
}

.go {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 12.5px;
  font-weight: 600;
  color: var(--brand);
  transition: gap var(--t), color var(--t);
}

.num-card:hover .go {
  gap: 9px;
}

@media (max-width: 560px) {
  .search {
    width: 100%;
  }

  .toolbar-right {
    width: 100%;
  }

  .hero-stats {
    gap: 14px;
  }
}
</style>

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
          <strong class="mono small">{{ updatedLabel }}</strong>
          <span>最近更新</span>
        </div>
      </div>
    </section>

    <div class="toolbar">
      <span class="count">
        共 <strong class="mono">{{ filtered.length }}</strong> 个号码
      </span>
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
          <DaysLeft :days-left="n.days_left" :expire-at="n.expire_at" :flag="false" />
          <span class="faint days-when">
            {{ n.expire_at ? `${shortTime(n.expire_at)} 到期` : '未设置到期时间' }}
          </span>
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
import DaysLeft from '@/components/DaysLeft.vue'
import EmptyState from '@/components/EmptyState.vue'
import Icon from '@/components/Icon.vue'
import RefreshButton from '@/components/RefreshButton.vue'
import { apiGet, ApiError } from '@/api/client'
import type { PublicNumber, PublicNumbersResponse } from '@/api/types'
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
  gap: var(--sp-5);
}

/* ---------- hero ---------- */

.hero {
  padding: clamp(4px, 2vw, 16px) 0 2px;
  max-width: 680px;
}

.eyebrow {
  display: inline-flex;
  align-items: center;
  gap: var(--sp-2);
  font-size: var(--fs-11);
  font-weight: var(--fw-semibold);
  letter-spacing: var(--ls-caps);
  color: var(--ink-2);
  text-transform: uppercase;
}

.hero h1 {
  margin-top: 12px;
  font-size: clamp(30px, 5vw, 44px);
  font-weight: var(--fw-bold);
  letter-spacing: -0.035em;
  line-height: 1.04;
  /* 渐变 #1：标题本身就是极光 */
  background: var(--grad-text);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}

.lede {
  margin-top: 12px;
  font-size: var(--fs-14);
  line-height: var(--lh-loose);
  color: var(--ink-2);
  max-width: 520px;
}

.hero-stats {
  display: flex;
  align-items: center;
  gap: var(--sp-5);
  margin-top: var(--sp-6);
}

.stat {
  display: flex;
  flex-direction: column;
  gap: 1px;
}

.stat strong {
  font-size: var(--fs-21);
  font-weight: var(--fw-bold);
  letter-spacing: var(--ls-tight);
  line-height: 1.2;
  color: var(--ink-1);
}

.stat strong.small {
  font-size: var(--fs-14);
  letter-spacing: 0;
  padding-top: 3px;
  color: var(--ink-2);
}

.stat span {
  font-size: var(--fs-10);
  color: var(--ink-3);
  letter-spacing: var(--ls-wide);
  text-transform: uppercase;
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
  gap: var(--sp-3);
  flex-wrap: wrap;
  padding-top: var(--sp-4);
  border-top: 1px solid var(--line);
}

.count {
  font-size: var(--fs-12);
  color: var(--ink-3);
}

.count strong {
  color: var(--ink-1);
  font-size: var(--fs-13);
}

.toolbar-right {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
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
  gap: var(--sp-3);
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
  gap: var(--sp-3);
  padding: var(--sp-4);
  cursor: pointer;
  position: relative;
  overflow: hidden;
}

.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-2);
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
  color: var(--acc);
  border-color: var(--acc-line);
  background: var(--acc-soft);
}

.fresh {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: var(--fs-10);
  font-weight: var(--fw-semibold);
  letter-spacing: var(--ls-wide);
  color: var(--ok);
  flex: none;
}

.phone {
  font-size: clamp(20px, 3.2vw, 25px);
  font-weight: var(--fw-bold);
  letter-spacing: 0.01em;
  line-height: 1.15;
  word-break: break-all;
  color: var(--ink-1);
}

.metrics {
  display: flex;
  align-items: center;
  gap: var(--sp-3);
  flex-wrap: wrap;
  font-size: var(--fs-11);
  color: var(--ink-3);
}

.metric {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.metric strong {
  color: var(--ink-2);
  font-size: var(--fs-12);
}

.days {
  display: flex;
  align-items: center;
  gap: var(--sp-2);
  flex-wrap: wrap;
  padding-top: var(--sp-1);
  border-top: 1px dashed var(--line);
}

.days-when {
  font-size: var(--fs-11);
  margin-left: auto;
}

.card-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--sp-2);
  margin-top: auto;
  padding-top: var(--sp-1);
}

.go {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: var(--fs-12);
  font-weight: var(--fw-semibold);
  color: var(--acc);
  transition:
    gap var(--t),
    color var(--t);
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
    gap: var(--sp-4);
  }
}
</style>

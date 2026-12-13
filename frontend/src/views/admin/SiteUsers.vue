<template>
  <section class="user-sheet" aria-labelledby="site-users-title" :aria-busy="loading">
    <header class="user-head">
      <div>
        <p class="eyebrow">SITE DIRECTORY</p>
        <h2 id="site-users-title" class="section-title">站点用户</h2>
        <p class="faint intro">查看独立站点账号、号码归属与登录状态；这里不包含管理员账号。</p>
      </div>
      <div class="user-actions">
        <AppButton size="sm" variant="outline" :loading="loading" @click="load(page)">
          <template #icon><Icon name="refresh" :size="15" /></template>刷新
        </AppButton>
      </div>
    </header>

    <div class="user-filters">
      <form class="search-form" role="search" @submit.prevent="applySearch">
        <AppInput v-model="q" icon="search" type="search" placeholder="搜索用户名或邮箱" aria-label="搜索站点用户名或邮箱" />
        <AppButton type="submit" size="sm" variant="outline">搜索</AppButton>
      </form>
      <DeskFilters :model-value="status" :options="STATUS_FILTERS" label="按站点账号状态筛选" @update:model-value="setStatus" />
    </div>

    <p v-if="!loading && !error" class="result-count faint" role="status">
      显示 <strong class="mono">{{ rows.length }}</strong> / <strong class="mono">{{ total }}</strong> 个站点账号
      <template v-if="appliedQuery"> · 搜索「{{ appliedQuery }}」</template>
    </p>

    <DeskState v-if="error" kind="error" title="无法读取站点用户" :hint="error">
      <template #action><AppButton variant="outline" size="sm" @click="load(page)">重试</AppButton></template>
    </DeskState>
    <DeskState v-else-if="loading && !rows.length" kind="loading" icon="clock" title="正在读取站点用户…" />
    <DeskState v-else-if="!rows.length" :icon="status || appliedQuery ? 'search' : 'users'"
      :title="status || appliedQuery ? '没有匹配的站点账号' : '尚无站点账号'"
      :hint="status || appliedQuery ? '可以清除筛选后重试。' : '站点用户注册或通过 NodeLoc 登录后会出现在这里。'">
      <template v-if="status || appliedQuery" #action><AppButton variant="outline" size="sm" @click="clearFilters">清除筛选</AppButton></template>
    </DeskState>

    <template v-if="rows.length">
      <div class="user-columns eyebrow" aria-hidden="true"><span>用户 / 来源</span><span>持有</span><span>注册 / 登录</span><span>状态</span></div>
      <ul class="user-list" role="list">
        <li v-for="user in rows" :key="user.id" class="user-row">
          <div class="user-identity">
            <strong class="mono">{{ user.username }}</strong>
            <p class="faint secondary">{{ user.email || '未同步邮箱' }}</p>
            <div class="user-tags">
              <span class="faint mono">#{{ user.id }}</span>
              <span v-if="user.oauth" class="pill brand"><Icon name="globe" :size="12" />NodeLoc</span>
              <span v-if="!user.password_set" class="pill warn">待设置密码</span>
            </div>
          </div>
          <div class="user-holdings">
            <span class="cell-label">持有</span>
            <span><strong class="mono">{{ user.numbers_count }}</strong> 个号码</span>
            <span class="faint">{{ user.redemptions_count }} 次兑换 · {{ user.sms_count }} 条私有短信</span>
          </div>
          <div class="user-times">
            <span class="cell-label">注册 / 登录</span>
            <span>注册 <time v-if="user.created_at" class="mono" :datetime="user.created_at">{{ dateTime(user.created_at) }}</time><span v-else>—</span></span>
            <span class="faint">登录 <time v-if="user.last_login_at" class="mono" :datetime="user.last_login_at">{{ dateTime(user.last_login_at) }}</time><span v-else>—</span></span>
          </div>
          <div class="user-status">
            <span class="cell-label">状态</span>
            <span class="pill" :class="user.status === 'active' ? 'ok' : 'mute'">
              <span class="dot" aria-hidden="true" />{{ user.status === 'active' ? '正常' : '已禁用' }}
            </span>
            <AppButton size="sm" variant="ghost" :loading="updating === user.id"
              :disabled="updating !== null" :aria-label="`${user.status === 'active' ? '禁用' : '启用'}站点用户 ${user.username}`"
              @click="toggle(user)">{{ user.status === 'active' ? '禁用' : '启用' }}</AppButton>
          </div>
        </li>
      </ul>
      <nav class="user-pager" aria-label="站点用户分页">
        <p class="faint" role="status">第 <strong class="mono">{{ page }}</strong> / {{ pages }} 页</p>
        <div v-if="pages > 1" class="user-actions">
          <AppButton size="sm" variant="outline" :disabled="loading || page <= 1" @click="load(page - 1)">上一页</AppButton>
          <AppButton size="sm" variant="outline" :disabled="loading || page >= pages" @click="load(page + 1)">下一页</AppButton>
        </div>
      </nav>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useDialog, useMessage } from 'naive-ui'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import DeskFilters from '@/components/admin/DeskFilters.vue'
import DeskState from '@/components/admin/DeskState.vue'
import Icon from '@/components/Icon.vue'
import { apiGet, apiPatch, ApiError } from '@/api/client'
import type { Paged, SiteUserRow } from '@/api/types'
import { dateTime } from '@/utils/time'

const message = useMessage()
const dialog = useDialog()
const rows = ref<SiteUserRow[]>([])
const total = ref(0)
const page = ref(1)
const size = 20
const status = ref('')
const q = ref('')
const appliedQuery = ref('')
const loading = ref(true)
const error = ref('')
const updating = ref<number | null>(null)
let request = 0

const STATUS_FILTERS = [
  { label: '全部', value: '' },
  { label: '正常', value: 'active' },
  { label: '已禁用', value: 'disabled' },
] as const
const pages = computed(() => Math.max(1, Math.ceil(total.value / size)))
const errorText = (err: unknown) => err instanceof ApiError ? err.message : '请求失败，请稍后重试。'

async function load(target = 1) {
  const ticket = ++request
  loading.value = true
  error.value = ''
  try {
    const data = await apiGet<Paged<SiteUserRow>>('/admin/site-users', {
      page: target, size, status: status.value || undefined, q: appliedQuery.value || undefined,
    })
    if (ticket !== request) return
    rows.value = data.items
    total.value = data.total
    page.value = data.page
  } catch (err) {
    if (ticket === request) error.value = errorText(err)
  } finally {
    if (ticket === request) loading.value = false
  }
}

function applySearch() {
  appliedQuery.value = q.value.trim()
  void load(1)
}
function setStatus(value: string) {
  if (value === status.value) return
  status.value = value
  void load(1)
}
function clearFilters() {
  q.value = ''
  appliedQuery.value = ''
  status.value = ''
  void load(1)
}

async function updateStatus(user: SiteUserRow, next: 'active' | 'disabled') {
  if (updating.value !== null) return
  updating.value = user.id
  try {
    const data = await apiPatch<SiteUserRow>(`/admin/site-users/${user.id}`, { status: next })
    rows.value = rows.value.map(row => row.id === data.id ? data : row)
    message.success(next === 'active' ? '站点账号已启用' : '站点账号已禁用，现有会话失效')
  } catch (err) {
    message.error(errorText(err))
  } finally {
    updating.value = null
  }
}

function toggle(user: SiteUserRow) {
  if (user.status !== 'active') {
    void updateStatus(user, 'active')
    return
  }
  dialog.warning({
    title: '禁用站点账号？',
    content: `${user.username} 将无法继续使用当前会话、兑换号码或查看私人短信。已持有号码与兑换记录不会删除。`,
    positiveText: '禁用账号',
    negativeText: '取消',
    onPositiveClick: () => updateStatus(user, 'disabled'),
  })
}

onMounted(() => { void load(1) })
</script>

<style scoped>
.user-sheet { display: grid; gap: 14px; min-width: 0; container-type: inline-size; }
.user-head, .user-filters, .user-pager, .user-actions { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 8px 12px; }
.user-head { border-bottom: 1px solid var(--line-strong); padding-bottom: 12px; }
.user-head h2 { margin: 3px 0 4px; }
.intro { max-width: 58ch; }
.search-form { display: flex; gap: 6px; flex: 1 1 260px; min-width: 0; }
.search-form :deep(.inp) { flex: 1 1 auto; }
.user-columns, .user-row {
  display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr) minmax(0, 1.15fr) minmax(120px, .62fr);
  gap: 10px clamp(10px, 1.8vw, 22px); align-items: center;
}
.user-columns { padding: 7px 12px; color: var(--ink-3); background: var(--muted-surface); border-radius: var(--r-sm) var(--r-sm) 0 0; font-size: var(--fs-12); }
.user-list { border: 1px solid var(--line); border-radius: 0 0 var(--r-sm) var(--r-sm); overflow: hidden; }
.user-row { padding: 13px 12px; border-top: 1px solid var(--line); background: var(--surface); overflow-wrap: anywhere; }
.user-row:first-child { border-top: 0; }
.user-identity, .user-holdings, .user-times, .user-status { display: grid; gap: 3px; min-width: 0; }
.user-identity strong { font-size: var(--fs-16); }
.user-tags { display: flex; flex-wrap: wrap; align-items: center; gap: 5px; margin-top: 2px; }
.secondary { font-size: var(--fs-12); }
.user-holdings > span, .user-times > span { font-size: var(--fs-12); }
.user-status { justify-items: start; }
.cell-label { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
.user-pager { padding-top: 2px; }
@container (max-width: 760px) {
  .user-columns { display: none; }
  .user-row { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .user-identity { grid-column: 1 / -1; }
  .user-status { justify-items: start; }
}
@container (max-width: 430px) {
  .user-row { grid-template-columns: minmax(0, 1fr); }
  .search-form { flex: 1 0 100%; }
}
@media (pointer: coarse) { .user-actions .btn { min-height: 44px; } }
</style>

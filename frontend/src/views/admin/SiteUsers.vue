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
            <AppButton size="sm" variant="ghost" :disabled="updating !== null" :aria-label="`查看站点用户 ${user.username} 的详情`" @click="openDetail(user)">详情</AppButton>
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

    <AppModal v-model="showDetail" :title="detail ? `站点用户 · ${detail.username}` : '站点用户'" wide>
      <DeskState v-if="detailLoading" kind="loading" icon="clock" title="正在读取用户资料…" />
      <DeskState v-else-if="detailError" kind="error" title="无法读取用户资料" :hint="detailError">
        <template #action><AppButton variant="outline" size="sm" @click="loadDetail()">重试</AppButton></template>
      </DeskState>
      <div v-else-if="detail" class="detail-stack">
        <dl class="detail-facts">
          <div><dt>账号</dt><dd class="mono">{{ detail.username }}</dd></div>
          <div><dt>邮箱</dt><dd>{{ detail.email || '未同步' }}</dd></div>
          <div><dt>来源</dt><dd>{{ detail.oauth ? 'NodeLoc 登录' : '站点注册' }} · {{ detail.password_set ? '已设密码' : '待设密码' }}</dd></div>
          <div><dt>注册</dt><dd>{{ detail.created_at ? dateTime(detail.created_at) : '—' }}</dd></div>
          <div><dt>最近登录</dt><dd>{{ detail.last_login_at ? dateTime(detail.last_login_at) : '—' }}</dd></div>
          <div><dt>持有</dt><dd>{{ detail.numbers_count }} 个号码 · {{ detail.api_keys_count || 0 }} 个 Key · {{ detail.sms_count }} 条短信</dd></div>
        </dl>

        <section class="detail-section" aria-labelledby="detail-numbers-title">
          <header class="detail-section-head">
            <h3 id="detail-numbers-title">持有号码</h3>
            <span v-if="detail.needs_upstream_renewal" class="pill warn">{{ detail.needs_upstream_renewal }} 个待真实续费</span>
          </header>
          <p v-if="!detail.numbers.length" class="faint">尚未持有号码。</p>
          <ul v-else class="detail-number-list" role="list">
            <li v-for="line in detail.numbers" :key="line.id" class="detail-number">
              <div>
                <RouterLink :to="`/admin/numbers/${line.id}`" class="mono detail-phone">{{ formatPhone(line.phone_number, line.phone_display) }}</RouterLink>
                <span class="faint mono">#{{ line.id }} · {{ line.country_code }}</span>
              </div>
              <div class="detail-number-time">
                <span class="faint">使用期</span>
                <span v-if="line.user_expire_at" class="mono">{{ dateTime(line.user_expire_at) }}</span>
                <span v-else class="faint">未设置</span>
              </div>
              <div class="detail-number-flags">
                <span v-if="line.needs_upstream_renewal" class="pill warn">待真实续费</span>
                <span v-else-if="line.service_state === 'ended'" class="pill bad">上游已结束</span>
                <span v-else class="pill ok">服务正常</span>
              </div>
            </li>
          </ul>
        </section>

        <section class="detail-section" aria-labelledby="detail-keys-title">
          <header class="detail-section-head"><h3 id="detail-keys-title">API Key</h3></header>
          <p v-if="!detail.api_keys.length" class="faint">尚未创建 API Key。</p>
          <ul v-else class="detail-key-list" role="list">
            <li v-for="key in detail.api_keys" :key="key.id">
              <strong>{{ key.name }}</strong>
              <code class="mono">{{ key.prefix }}</code>
              <span class="faint">{{ key.all_numbers ? '全部号码' : '指定号码' }} · {{ key.last_used_at ? `最近 ${dateTime(key.last_used_at)}` : '尚未使用' }}</span>
            </li>
          </ul>
        </section>

        <div class="detail-actions">
          <AppButton size="sm" variant="outline" :loading="acting === 'logout'" :disabled="!!acting" @click="forceLogout">
            <template #icon><Icon name="logout" :size="14" /></template>强制下线
          </AppButton>
          <AppButton size="sm" variant="ghost" :loading="acting === 'unbind'" :disabled="!!acting || !detail.oauth || !detail.password_set" @click="unbindOauth">
            <template #icon><Icon name="globe" :size="14" /></template>解除 NodeLoc 绑定
          </AppButton>
          <AppButton size="sm" :variant="detail.status === 'active' ? 'ghost' : 'primary'" :loading="updating === detail.id" :disabled="!!acting || updating !== null" @click="toggle(detail)">
            {{ detail.status === 'active' ? '禁用账号' : '启用账号' }}
          </AppButton>
        </div>
      </div>
      <template #footer><AppButton variant="ghost" @click="showDetail = false">关闭</AppButton></template>
    </AppModal>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useDialog, useMessage } from 'naive-ui'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import AppModal from '@/components/AppModal.vue'
import DeskFilters from '@/components/admin/DeskFilters.vue'
import DeskState from '@/components/admin/DeskState.vue'
import Icon from '@/components/Icon.vue'
import { apiGet, apiPatch, apiPost, ApiError } from '@/api/client'
import type { Paged, SiteUserDetail, SiteUserRow } from '@/api/types'
import { formatPhone } from '@/utils/format'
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
const showDetail = ref(false)
const detailId = ref<number | null>(null)
const detail = ref<SiteUserDetail | null>(null)
const detailLoading = ref(false)
const detailError = ref('')
const acting = ref<'' | 'logout' | 'unbind'>('')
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
    if (showDetail.value) void loadDetail()
  }
}


async function openDetail(user: SiteUserRow) {
  showDetail.value = true
  detailId.value = user.id
  detail.value = null
  detailError.value = ''
  await loadDetail()
}

async function loadDetail() {
  const id = detailId.value
  if (!showDetail.value || !id) return
  detailLoading.value = true
  detailError.value = ''
  try {
    detail.value = await apiGet<SiteUserDetail>(`/admin/site-users/${id}`)
  } catch (err) {
    detailError.value = errorText(err)
  } finally {
    detailLoading.value = false
  }
}

async function runAction(action: 'logout' | 'unbind', requestFn: () => Promise<unknown>, success: string) {
  if (!detail.value || acting.value) return
  acting.value = action
  try {
    await requestFn()
    message.success(success)
    await Promise.all([load(page.value), loadDetail()])
  } catch (err) {
    message.error(errorText(err))
  } finally {
    acting.value = ''
  }
}

function forceLogout() {
  if (!detail.value) return
  const id = detail.value.id
  const username = detail.value.username
  dialog.warning({
    title: '强制下线？',
    content: `${username} 的现有站点会话会立即失效，需要重新登录。`,
    positiveText: '强制下线',
    negativeText: '取消',
    onPositiveClick: () => runAction('logout', () => apiPost(`/admin/site-users/${id}/logout`), '已强制下线'),
  })
}

function unbindOauth() {
  if (!detail.value) return
  const id = detail.value.id
  const username = detail.value.username
  dialog.warning({
    title: '解除 NodeLoc 绑定？',
    content: `${username} 之后只能用站点密码登录。请确认该账号已设置密码。`,
    positiveText: '解除绑定',
    negativeText: '取消',
    onPositiveClick: () => runAction('unbind', () => apiPost(`/admin/site-users/${id}/unbind-oauth`), '已解除绑定'),
  })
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

.detail-stack { display: grid; gap: 14px; min-width: 0; }
.detail-facts { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px 16px; margin: 0; padding-bottom: 12px; border-bottom: 1px solid var(--line); }
.detail-facts div { display: grid; gap: 2px; min-width: 0; }
.detail-facts dt { color: var(--ink-3); font-size: var(--fs-12); }
.detail-facts dd { margin: 0; font-size: var(--fs-13); overflow-wrap: anywhere; }
.detail-section { display: grid; gap: 7px; }
.detail-section-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 6px 12px; }
.detail-section-head h3 { font-size: var(--fs-15, 15px); }
.detail-number-list, .detail-key-list { display: grid; border: 1px solid var(--line); border-radius: var(--r-sm); }
.detail-number { display: grid; grid-template-columns: minmax(0, 1.2fr) minmax(0, 1fr) auto; gap: 6px 12px; align-items: center; padding: 9px 11px; overflow-wrap: anywhere; }
.detail-number + .detail-number, .detail-key-list li + li { border-top: 1px solid var(--line); }
.detail-number > div { display: grid; gap: 2px; min-width: 0; }
.detail-phone { color: var(--acc); font-weight: 650; }
.detail-number-time, .detail-number-flags { display: flex; align-items: center; flex-wrap: wrap; gap: 4px 8px; }
.detail-key-list li { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 10px; padding: 8px 11px; font-size: var(--fs-13); }
.detail-key-list code { color: var(--acc); }
.detail-actions { display: flex; flex-wrap: wrap; gap: 7px; padding-top: 4px; border-top: 1px solid var(--line); }
@container (max-width: 620px) {
  .detail-facts { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .detail-number { grid-template-columns: minmax(0, 1fr); }
}
@media (pointer: coarse) { .user-actions .btn, .detail-actions .btn { min-height: 44px; } }
</style>

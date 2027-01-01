<template>
  <section class="sd-stack api-panel" aria-labelledby="api-keys-title">
    <header class="sd-toolbar">
      <div>
        <p class="eyebrow accent">AGENT ACCESS</p>
        <h2 id="api-keys-title" class="section-title">API / MCP 接入</h2>
        <p class="sd-note">
          创建 API Key 后，Agent 可以通过 MCP 端点读取<strong>你名下</strong>的号码与验证码。
          Key 只在创建时显示一次，请像密码一样保存。
        </p>
      </div>
      <AppButton variant="outline" size="sm" :loading="loading" @click="load">
        <template #icon><Icon name="refresh" :size="15" /></template>刷新 Key
      </AppButton>
    </header>

    <div v-if="errorText" class="notice bad" role="alert">
      <Icon name="alert" :size="17" /><span>{{ errorText }}</span>
      <AppButton variant="outline" size="sm" @click="load">重试</AppButton>
    </div>

    <template v-else>
      <section class="card endpoint-card" aria-labelledby="mcp-endpoint-title">
        <div class="endpoint-main">
          <p class="eyebrow">MCP ENDPOINT</p>
          <h3 id="mcp-endpoint-title" class="endpoint-title">Streamable HTTP</h3>
          <code class="endpoint-url mono">{{ endpointUrl }}</code>
          <p v-if="data && !data.mcp_enabled" class="notice warn compact">
            <Icon name="alert" :size="15" />管理员暂时关闭了 MCP 接入，已有 Key 也会被拒绝。
          </p>
          <p v-else class="sd-note">
            通过 <code class="mono">Authorization: Bearer &lt;API Key&gt;</code> 认证。
            即时刷新受速率限制：每个 Key 每分钟 {{ data?.refresh_limit_per_minute ?? '—' }} 次，
            同一号码间隔 {{ data?.refresh_interval_seconds ?? '—' }} 秒。
          </p>
        </div>
        <CopyButton :text="endpointUrl" label="复制端点" variant="outline" />
      </section>

      <p v-if="justCreated" class="notice ok created-key" role="status" tabindex="-1" ref="createdNotice">
        <Icon name="key" :size="17" />
        <span>
          新 Key 已创建：<code class="mono key-secret">{{ justCreated }}</code><br />
          这是唯一一次显示完整 Key，关闭后只能看到前缀。
        </span>
        <CopyButton :text="justCreated" label="复制 Key" variant="outline" />
      </p>

      <section v-if="data" class="card key-form" aria-labelledby="key-create-title">
        <header class="key-form-head">
          <div>
            <p class="eyebrow">NEW KEY</p>
            <h3 id="key-create-title" class="key-form-title">创建 API Key</h3>
          </div>
          <span class="quota"><span class="sd-note">{{ data.items.length }} / {{ data.key_limit }} 个</span>
            <span class="quota-bar" role="progressbar" aria-label="API Key 配额使用" :aria-valuenow="data.items.length" aria-valuemin="0" :aria-valuemax="data.key_limit">
              <i :style="{ width: `${Math.min(100, data.key_limit ? data.items.length / data.key_limit * 100 : 0)}%` }" />
            </span></span>
        </header>
        <form class="key-form-grid" @submit.prevent="submit">
          <div class="field">
            <label class="field-label" for="api-key-name">名称</label>
            <AppInput v-model="name" input-id="api-key-name" :maxlength="48" placeholder="例如：登录助手"
              autocomplete="off" described-by="api-key-name-hint" :disabled="creating" />
            <p id="api-key-name-hint" class="field-hint">只用于区分用途，不会发送给号码对应的服务。</p>
          </div>
          <div class="field">
            <span class="field-label" id="api-key-scope-label">号码范围</span>
            <AppSelect v-model="scope" :options="scopeOptions" ariaLabel="API Key 可访问的号码范围" />
            <p class="field-hint">
              {{ scope === 'all' ? '包含现在与以后兑换的全部号码。' : '只允许访问下面勾选的号码。' }}
            </p>
          </div>
          <fieldset v-if="scope === 'some'" class="number-picker">
            <legend class="field-label">选择号码</legend>
            <p v-if="!data.numbers.length" class="field-hint">还没有号码，请先到「号码兑换」领取。</p>
            <label v-for="number in data.numbers" :key="number.id" class="number-option"
              :class="{ checked: picked.includes(number.id) }">
              <input type="checkbox" :value="number.id" :checked="picked.includes(number.id)"
                @change="toggleNumber(number.id)" />
              <span class="mono">{{ formatPhone(number.phone_display) }}</span>
              <span class="faint mono">#{{ number.id }} · {{ number.country_code }}</span>
            </label>
          </fieldset>
          <div class="field">
            <label class="field-label" for="api-key-expiry">有效期</label>
            <AppSelect v-model="expiry" :options="expiryOptions" ariaLabel="API Key 有效期" />
            <p class="field-hint">到期后 Key 自动失效，可随时在这里撤销。</p>
          </div>
          <div class="key-form-actions">
            <p class="field-hint">{{ canCreate ? '创建后请立即复制，页面不会再次显示完整 Key。' : createHint }}</p>
            <AppButton type="submit" variant="primary" :loading="creating" :disabled="!canCreate">
              <template #icon><Icon name="key" :size="15" /></template>创建 Key
            </AppButton>
          </div>
        </form>
      </section>

      <section v-if="data" class="card key-list" aria-labelledby="key-list-title">
        <header class="key-form-head">
          <div>
            <p class="eyebrow">EXISTING KEYS</p>
            <h3 id="key-list-title" class="key-form-title">我的 Key</h3>
          </div>
        </header>
        <EmptyState v-if="!data.items.length" icon="key" title="还没有 API Key"
          hint="按上面的表单创建一个，Agent 才能连接 MCP 端点。" />
        <ul v-else role="list" class="key-rows">
          <li v-for="key in data.items" :key="key.id" class="key-row" :class="{ expired: key.state !== 'active' }">
            <div class="key-identity">
              <strong>{{ key.name }}</strong>
              <code class="mono key-prefix">{{ key.prefix }}</code>
              <p class="sd-note">{{ scopeLabel(key) }}</p>
            </div>
            <dl class="key-meta">
              <div><dt>最近使用</dt><dd>{{ key.last_used_at ? dateTime(key.last_used_at) : '尚未使用' }}</dd></div>
              <div><dt>调用次数</dt><dd class="mono">{{ formatInt(key.request_count) }}</dd></div>
              <div><dt>创建</dt><dd>{{ key.created_at ? dateTime(key.created_at) : '—' }}</dd></div>
              <div><dt>有效期</dt><dd>{{ key.expires_at ? `至 ${dateTime(key.expires_at)}` : '长期有效' }}</dd></div>
            </dl>
            <div class="key-actions">
              <span v-if="key.state === 'expired'" class="pill warn">已过期</span>
              <span v-else-if="key.state === 'active'" class="pill ok"><span class="dot" aria-hidden="true" />使用中</span>
              <AppButton variant="ghost" size="sm" :loading="revoking === key.id" :disabled="revoking !== null"
                :aria-label="`撤销 API Key ${key.name}`" @click="confirmRevoke(key)">撤销</AppButton>
            </div>
          </li>
        </ul>
      </section>

      <details v-if="data" class="card key-help">
        <summary><Icon name="link" :size="15" />在 Agent 中接入</summary>
        <p class="sd-note">把下面的配置放进支持 MCP Streamable HTTP 的客户端（例如 Claude Desktop 的
          <code class="mono">mcpServers</code>），再把示例 Key 换成你自己的。</p>
        <div class="help-code-wrap"><pre class="mono help-code">{{ sampleConfig }}</pre>
          <CopyButton :text="sampleConfig" label="复制配置" variant="outline" /></div>
        <p class="sd-note">可用工具：<code class="mono">list_numbers</code>、
          <code class="mono">list_messages</code>、<code class="mono">get_latest_code</code>、
          <code class="mono">wait_for_code</code>、<code class="mono">refresh_number</code>。
          返回的时间都是<strong>站点使用期</strong>，不是运营商的真实到期时间。</p>
      </details>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { useDialog, useMessage } from '@/feedback'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import AppSelect from '@/components/AppSelect.vue'
import CopyButton from '@/components/CopyButton.vue'
import EmptyState from '@/components/EmptyState.vue'
import Icon from '@/components/Icon.vue'
import { apiDelete, apiGet, apiPost, ApiError } from '@/api/client'
import type { SiteApiKey, SiteApiKeyCreated, SiteApiKeysData } from '@/api/siteTypes'
import { formatInt, formatPhone } from '@/utils/format'
import { dateTime } from '@/utils/time'

const message = useMessage()
const dialog = useDialog()
const data = ref<SiteApiKeysData | null>(null)
const loading = ref(true)
const errorText = ref('')
const creating = ref(false)
const revoking = ref<number | null>(null)
const justCreated = ref('')
const createdNotice = ref<HTMLElement | null>(null)
const name = ref('')
const scope = ref('all')
const expiry = ref('0')
const picked = ref<number[]>([])
let revokeTicket = 0

const scopeOptions = [
  { label: '全部号码（含以后新兑换）', value: 'all' },
  { label: '仅指定号码', value: 'some' },
]
const expiryOptions = [
  { label: '长期有效', value: '0' },
  { label: '30 天', value: '30' },
  { label: '90 天', value: '90' },
  { label: '365 天', value: '365' },
]
const endpointUrl = computed(() => typeof window === 'undefined'
  ? '/api/mcp' : `${window.location.origin}/api/mcp`)
const canCreate = computed(() => !!name.value.trim() && !creating.value
  && (scope.value === 'all' || picked.value.length > 0))
const createHint = computed(() => {
  if (!name.value.trim()) return '先给 Key 起一个名称。'
  if (scope.value === 'some' && !picked.value.length) return '至少勾选一个号码，或改成全部号码。'
  return ''
})
const sampleConfig = computed(() => JSON.stringify({
  mcpServers: {
    kaoqysms: {
      type: 'http',
      url: endpointUrl.value,
      headers: { Authorization: 'Bearer ksms_你的 Key' },
    },
  },
}, null, 2))

function scopeLabel(key: SiteApiKey) {
  if (key.all_numbers) return '全部号码'
  if (!key.numbers.length) return '号码已不在名下'
  return `仅 ${key.numbers.map(n => `#${n.id} ${formatPhone(n.phone_display)}`).join('、')}`
}
function toggleNumber(id: number) {
  picked.value = picked.value.includes(id)
    ? picked.value.filter(value => value !== id)
    : [...picked.value, id]
}
async function load() {
  loading.value = true
  errorText.value = ''
  try {
    data.value = await apiGet<SiteApiKeysData>('/site/api-keys')
    if (data.value?.items.length && name.value === '') name.value = ''
  } catch (err) {
    errorText.value = err instanceof ApiError ? err.message : '无法读取 API Key'
  } finally {
    loading.value = false
  }
}
async function submit() {
  if (!canCreate.value) return
  creating.value = true
  justCreated.value = ''
  try {
    const created = await apiPost<SiteApiKeyCreated>('/site/api-keys', {
      name: name.value.trim(),
      number_ids: scope.value === 'all' ? null : [...picked.value],
      expires_in_days: Number(expiry.value) || 0,
    })
    justCreated.value = created.key
    name.value = ''
    picked.value = []
    await load()
    await nextTick()
    createdNotice.value?.focus()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '创建 API Key 失败')
  } finally {
    creating.value = false
  }
}
function confirmRevoke(key: SiteApiKey) {
  dialog.warning({
    title: '撤销这个 API Key？',
    content: `${key.name}（${key.prefix}）会立即失效，正在使用它的 Agent 将收到 401。此操作不可恢复。`,
    positiveText: '撤销 Key',
    negativeText: '取消',
    onPositiveClick: () => revoke(key),
  })
}
async function revoke(key: SiteApiKey) {
  if (revoking.value !== null) return
  const ticket = ++revokeTicket
  revoking.value = key.id
  try {
    await apiDelete(`/site/api-keys/${key.id}`)
    if (ticket !== revokeTicket) return
    if (justCreated.value) justCreated.value = ''
    await load()
    message.success('API Key 已撤销')
  } catch (err) {
    if (ticket === revokeTicket) message.error(err instanceof ApiError ? err.message : '撤销失败')
  } finally {
    if (ticket === revokeTicket) revoking.value = null
  }
}
onMounted(load)
</script>

<style scoped>
.api-panel { container-type: inline-size; }
.section-title { margin: 4px 0 6px; }
.card { border: 1px solid var(--line); border-radius: var(--r-lg); background: var(--surface); min-width: 0; }
.endpoint-card {
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
  gap: 12px 18px; padding: clamp(16px, 2.6vw, 24px);
  border-color: var(--desk); color: var(--desk-ink); --focus-color: var(--desk-signal);
  background:
    radial-gradient(380px 180px at 100% -50%, var(--desk-soft), transparent 65%),
    radial-gradient(var(--desk-line) 1px, transparent 1px) 0 0 / 20px 20px,
    var(--desk);
  box-shadow: var(--sh-1);
}
.endpoint-card .eyebrow { color: var(--desk-signal); }
.endpoint-card .sd-note { color: var(--desk-dim); }
.endpoint-card .sd-note code { color: var(--desk-signal); }
.endpoint-card :deep(.btn) { color: var(--desk-signal); border-color: var(--desk-line); background: color-mix(in srgb, var(--desk-soft) 55%, transparent); }
.endpoint-card :deep(.btn:hover) { background: var(--desk-soft); }
.endpoint-main { min-width: 0; display: grid; gap: 5px; }
.endpoint-title { font-size: var(--fs-16); }
.endpoint-url {
  display: block; width: fit-content; max-width: 100%; padding: 7px 11px; border: 1px solid var(--desk-line);
  border-radius: var(--r-sm); background: color-mix(in srgb, var(--desk-soft) 45%, transparent);
  font-size: var(--fs-13); overflow-wrap: anywhere; color: var(--desk-signal);
}
.quota { display: inline-flex; align-items: center; gap: 9px; }
.quota-bar { width: 84px; height: 6px; border-radius: var(--r-full); background: var(--muted-surface-2); overflow: hidden; }
.quota-bar i { display: block; height: 100%; border-radius: inherit; background: var(--acc); transition: width var(--t-slow); }
.help-code-wrap { display: grid; justify-items: end; gap: 8px; }
.help-code-wrap .help-code { width: 100%; }
.endpoint-card .sd-note { max-width: 62ch; }
.notice.compact { padding: 6px 9px; }
.created-key { align-items: flex-start; }
.key-secret { overflow-wrap: anywhere; }
.key-form { display: grid; gap: 12px; padding: clamp(14px, 2.4vw, 22px); }
.key-form-head { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 6px 12px; }
.key-form-title { font-size: var(--fs-18, 18px); }
.key-form-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px 14px; }
.key-form-grid .field { display: grid; gap: 5px; align-content: start; min-width: 0; }
.number-picker { grid-column: 1 / -1; display: flex; flex-wrap: wrap; gap: 7px; margin: 0; padding: 10px; border: 1px solid var(--line); border-radius: var(--r-sm); }
.number-picker legend { padding: 0 4px; }
.number-picker .field-hint { flex: 1 0 100%; margin: 0; }
.number-option {
  display: inline-flex; align-items: center; gap: 7px; min-height: 40px; padding: 5px 10px;
  border: 1px solid var(--line); border-radius: var(--r-xs); cursor: pointer; font-size: var(--fs-13);
}
.number-option.checked { border-color: var(--acc); background: var(--acc-soft); }
.number-option input { inline-size: 16px; block-size: 16px; accent-color: var(--acc); }
.key-form-actions { grid-column: 1 / -1; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px 12px; padding-top: 4px; }
.key-form-actions .field-hint { flex: 1 1 28ch; margin: 0; }
.key-list { padding: clamp(14px, 2.4vw, 22px); display: grid; gap: 10px; }
.key-rows { display: grid; gap: 0; border: 1px solid var(--line); border-radius: var(--r-sm); }
.key-row {
  display: grid; grid-template-columns: minmax(0, 1.3fr) minmax(0, 1.5fr) auto;
  align-items: center; gap: 8px 16px; padding: 12px; overflow-wrap: anywhere;
  content-visibility: auto; contain-intrinsic-size: auto 76px;
}
@media (hover: hover) { .key-row { transition: background var(--t); } .key-row:hover { background: var(--acc-soft-2); } }
.key-row + .key-row { border-top: 1px solid var(--line); }
.key-row.expired { opacity: .62; }
.key-identity { display: grid; gap: 2px; min-width: 0; }
.key-prefix { font-size: var(--fs-12); color: var(--acc); }
.key-meta { display: flex; flex-wrap: wrap; gap: 4px 16px; margin: 0; }
.key-meta div { display: grid; gap: 1px; min-width: 0; }
.key-meta dt { color: var(--ink-3); font-size: var(--fs-11); }
.key-meta dd { margin: 0; font-size: var(--fs-12); }
.key-actions { display: flex; align-items: center; gap: 6px; justify-content: flex-end; }
.key-help { padding: clamp(12px, 2vw, 18px); }
.key-help summary { display: flex; align-items: center; gap: 7px; min-height: var(--touch); cursor: pointer; font-weight: var(--fw-semibold); }
.help-code {
  margin: 9px 0; padding: 11px 12px; overflow-x: auto; border: 1px solid var(--line);
  border-radius: var(--r-sm); background: var(--bg); font-size: var(--fs-12); line-height: 1.55;
}
@container (max-width: 720px) {
  .key-form-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .key-row { grid-template-columns: minmax(0, 1fr) auto; }
  .key-meta { grid-column: 1 / -1; }
}
@container (max-width: 470px) {
  .key-form-grid { grid-template-columns: minmax(0, 1fr); }
  .endpoint-card { align-items: flex-start; }
}
@media (pointer: coarse) { .key-actions :deep(.btn) { min-height: 44px; } }
</style>

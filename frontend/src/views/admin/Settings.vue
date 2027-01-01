<template>
  <div class="settings-desk">
    <div v-if="loading || loadError" class="settings-sheet">
      <DeskState v-if="loading" kind="loading" icon="clock" title="正在读取系统配置…" />
      <DeskState v-else kind="error" title="无法读取系统配置" :hint="loadError">
        <template #action><AppButton variant="outline" size="sm" @click="load">重试</AppButton></template>
      </DeskState>
    </div>

    <template v-else>
      <nav class="settings-index" aria-label="设置分组">
        <div class="settings-search-row">
          <div class="settings-search">
            <AppInput v-model="settingsQuery" icon="search" type="search" placeholder="搜索设置，如 推送 / 密码 / MCP"
              aria-label="搜索设置分组" @keydown.enter.prevent="jumpToFirst" @keydown.esc="settingsQuery = ''" />
            <ul v-if="settingsQuery.trim()" class="settings-results" role="listbox" aria-label="匹配的设置分组">
              <li v-for="section in settingsResults" :key="section.id">
                <button type="button" role="option" aria-selected="false" @click="jumpTo(section.id)">{{ section.label }}</button>
              </li>
              <li v-if="!settingsResults.length" class="settings-none faint">没有匹配的设置分组</li>
            </ul>
          </div>
          <span class="settings-index-hint faint">{{ SETTINGS_SECTIONS.length }} 个分组 · 标签可横向滑动</span>
        </div>
        <div ref="settingsTabs" class="settings-tabs">
          <a v-for="section in SETTINGS_SECTIONS" :key="section.id" :href="`#${section.id}`"
            class="settings-tab" :class="{ active: section.id === activeSection }"
            :aria-current="section.id === activeSection ? 'true' : undefined"
            @click.prevent="jumpTo(section.id)">{{ section.label }}</a>
        </div>
      </nav>

      <!-- novalidate：校验以 validateSettingsForm 为准。既有值可能超出输入框的
           min/max（如环境变量把前台限流设为 120 > 上限 60），原生约束校验会
           静默拦截整个表单提交，导致任何设置都保存不了且无错误提示。 -->
      <form class="settings-sheet config-form" aria-label="系统配置" novalidate @submit.prevent="save">
        <fieldset class="config-fields" :disabled="saving">
          <TelegramSettings :form="f" :saved-bot-token-mask="savedBotTokenMask" :telegram-bot-link="botLink"
            :sms-number-ids="smsNumberIds" :can-test-telegram="canTest" :testing="testing" :saving="saving"
            :test-result="testResult" :test-tone="testTone" @test="testTg" />
          <OAuthSettings :form="f" :secret-set="secretsSet.nodeloc_oauth_client_secret"
            :server-callback="serverCallback" :oauth-callback="oauthCallback" :callback-insecure="callbackInsecure" />
          <SiteSettings :form="f" :secrets-set="secretsSet" />
          <ScheduleSettings :form="f" />
          <UpstreamSettings :form="f" />
          <McpSettings :form="f" />
        </fieldset>
        <footer class="save-bar">
          <p v-if="saveError" class="notice bad save-error" role="alert">{{ saveError }}</p>
          <p class="save-state" :class="dirty ? 'dirty' : 'faint'" role="status">{{ saving ? '正在保存…' : dirty ? '有未保存的设置' : '没有待保存的修改' }}</p>
          <div class="inline-actions">
            <AppButton variant="ghost" :disabled="!dirty || saving" @click="reset">撤销修改</AppButton>
            <AppButton type="submit" variant="primary" :loading="saving" :disabled="!dirty || testing">
              <template #icon><Icon name="check" :size="15" /></template>保存设置
            </AppButton>
          </div>
        </footer>
      </form>
    </template>

    <ProviderSettings />
    <OpsSettings />
    <PasswordSettings />
  </div>
</template>

<script setup lang="ts">
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import { confirmDialog, useMessage } from '@/feedback'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import Icon from '@/components/Icon.vue'
import DeskState from '@/components/admin/DeskState.vue'
import TelegramSettings from '@/components/admin/settings/TelegramSettings.vue'
import OAuthSettings from '@/components/admin/settings/OAuthSettings.vue'
import SiteSettings from '@/components/admin/settings/SiteSettings.vue'
import ScheduleSettings from '@/components/admin/settings/ScheduleSettings.vue'
import UpstreamSettings from '@/components/admin/settings/UpstreamSettings.vue'
import McpSettings from '@/components/admin/settings/McpSettings.vue'
import PasswordSettings from '@/components/admin/settings/PasswordSettings.vue'
import ProviderSettings from '@/components/admin/settings/ProviderSettings.vue'
// 运维面板懒加载：自检/备份列表代码不进 Settings 主 chunk（体积预算）。
const OpsSettings = defineAsyncComponent(
  () => import('@/components/admin/settings/OpsSettings.vue'))
import '@/components/admin/settings/settings.css'
import { apiGet, apiPost, apiPut, ApiError } from '@/api/client'
import {
  buildValues, canTestTelegram, clearedAfterSave, emptySettings, hasUnusableSecret,
  isCallbackInsecure, oauthCallbackUrl, parseSettings, parseSmsNumberIds, redactSecret,
  telegramBotUrl, tokenMask, validateSettingsForm,
  type SecretsSet, type SettingsForm,
} from '@/utils/settingsForm'
import { SETTINGS_SECTIONS, searchSettings } from '@/utils/settingsSearch'

const message = useMessage()
const settingsQuery = ref('')
const settingsResults = computed(() => searchSettings(settingsQuery.value))
const activeSection = ref(SETTINGS_SECTIONS[0].id)
const settingsTabs = ref<HTMLElement | null>(null)
let sectionObserver: IntersectionObserver | undefined

function markActive(id: string) {
  if (activeSection.value === id) return
  activeSection.value = id
  settingsTabs.value?.querySelector<HTMLElement>(`a[href="#${id}"]`)
    ?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
}

/** 滚动高亮当前分组；运维面板异步加载，观察时逐个查 DOM，缺失则跳过。 */
function observeSections() {
  sectionObserver?.disconnect()
  sectionObserver = new IntersectionObserver((entries) => {
    const visible = entries.filter(e => e.isIntersecting)
      .sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)[0]
    if (visible) markActive(visible.target.id)
  }, { rootMargin: '-18% 0px -72% 0px' })
  for (const section of SETTINGS_SECTIONS) {
    const el = document.getElementById(section.id)
    if (el) sectionObserver.observe(el)
  }
}

/** 跳转到设置分组并短暂高亮；尊重减少动态偏好。 */
function jumpTo(id: string) {
  const el = document.getElementById(id)
  if (!el) return
  markActive(id)
  settingsQuery.value = ''
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  el.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' })
  el.classList.remove('settings-flash')
  // 重启动画：强制 reflow 后再加类。
  void el.offsetWidth
  el.classList.add('settings-flash')
  window.setTimeout(() => el.classList.remove('settings-flash'), 1600)
  const focusable = el.querySelector<HTMLElement>('input, select, textarea, button')
  focusable?.focus({ preventScroll: true })
}

function jumpToFirst() {
  const first = settingsResults.value[0]
  if (first) jumpTo(first.id)
}

const loading = ref(true)
const loadError = ref('')
const saving = ref(false)
const saveError = ref('')
const testing = ref(false)
const testResult = ref('')
const testTone = ref<'ok' | 'bad'>('ok')
const f = ref<SettingsForm>(emptySettings())
const baseline = ref<SettingsForm>(emptySettings())
const snapshot = ref('')
const secretsSet = ref<SecretsSet>({ mail_admin_password: false, nodeloc_oauth_client_secret: false, cf_turnstile_secret: false })
const savedBotTokenMask = ref('')
const serverCallback = ref('')
const callbackInsecure = computed(() => isCallbackInsecure(serverCallback.value))
const oauthCallback = computed(() => oauthCallbackUrl(f.value,
  typeof window === 'undefined' ? undefined : window.location.origin))
const botLink = computed(() => telegramBotUrl(f.value.tg_bot_username))
const smsNumberIds = computed(() => parseSmsNumberIds(f.value.tg_sms_number_ids))
const canTest = computed(() => canTestTelegram(baseline.value, savedBotTokenMask.value))
const dirty = computed(() => snapshot.value !== ''
  && (hasUnusableSecret(f.value) || JSON.stringify(buildValues(f.value)) !== snapshot.value))

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    try {
      const status = await apiGet<{ callback_url?: string }>('/site/oauth/nodeloc/status')
      serverCallback.value = status.callback_url || ''
    } catch { serverCallback.value = '' }
    const data = await apiGet<Record<string, unknown>>('/admin/settings')
    const parsed = parseSettings(data)
    savedBotTokenMask.value = parsed.savedBotTokenMask
    secretsSet.value = parsed.secretsSet
    f.value = { ...parsed.form }
    baseline.value = { ...parsed.form }
    snapshot.value = JSON.stringify(buildValues(f.value))
  } catch (err) {
    loadError.value = err instanceof ApiError ? err.message : '加载设置失败'
  } finally {
    loading.value = false
    void nextTick(observeSections)
  }
}

function reset() {
  f.value = { ...baseline.value }
  saveError.value = ''
}

async function save() {
  if (loading.value || loadError.value || saving.value || testing.value || !dirty.value) return
  const invalid = validateSettingsForm(f.value, secretsSet.value)
  if (invalid) {
    saveError.value = invalid
    return
  }
  saving.value = true
  saveError.value = ''
  const values = buildValues(f.value)
  try {
    const data = await apiPut<Record<string, unknown>>('/admin/settings', { values })
    if (data && 'tg_bot_token' in data) savedBotTokenMask.value = tokenMask(data.tg_bot_token)
    else if (values.tg_bot_token) savedBotTokenMask.value = '••••••••'
    if (values.mail_admin_password) secretsSet.value.mail_admin_password = true
    if (values.cf_turnstile_secret) secretsSet.value.cf_turnstile_secret = true
    if (values.nodeloc_oauth_client_secret) secretsSet.value.nodeloc_oauth_client_secret = true
    f.value = clearedAfterSave(f.value)
    baseline.value = { ...f.value }
    snapshot.value = JSON.stringify(buildValues(f.value))
    testResult.value = ''
    message.success('设置已保存')
  } catch (err) {
    const reason = err instanceof ApiError && err.status >= 400 && err.status < 500 ? err.message : '保存设置失败'
    saveError.value = redactSecret(reason, f.value.tg_bot_token.trim())
  } finally {
    saving.value = false
  }
}

async function testTg() {
  if (testing.value || saving.value || loadError.value || !canTest.value) return
  testing.value = true
  testResult.value = ''
  try {
    const result = await apiPost<{ sent: boolean }>('/admin/settings/tg/test')
    testTone.value = result.sent ? 'ok' : 'bad'
    testResult.value = result.sent ? '测试消息已发送，请查看已配置的管理员会话。' : '测试消息未发出，请检查已保存的设置。'
  } catch (err) {
    testTone.value = 'bad'
    testResult.value = err instanceof ApiError && err.status === 429 ? '测试请求过于频繁，请稍后重试。' : '测试消息发送失败，请检查共享机器人和已保存的管理员 Chat ID。'
  } finally {
    testing.value = false
  }
}

// 未保存保护：站内跳转弹确认框，关标签页走浏览器原生提示。
onBeforeRouteLeave(async () => {
  if (!dirty.value || saving.value) return true
  return confirmDialog({
    title: '放弃未保存的设置？',
    content: '你有修改还没有保存，离开后这些修改会丢失。',
    positiveText: '放弃修改',
    negativeText: '继续编辑',
  })
})
function warnUnload(event: BeforeUnloadEvent) {
  if (!dirty.value || saving.value) return
  event.preventDefault()
}
onMounted(() => {
  window.addEventListener('beforeunload', warnUnload)
  void load()
})
onBeforeUnmount(() => { window.removeEventListener('beforeunload', warnUnload); sectionObserver?.disconnect() })
</script>

<style scoped>
.settings-desk { display: grid; gap: 18px; min-width: 0; container-type: inline-size; }
.settings-index {
  position: sticky; top: 8px; z-index: 6; display: grid; gap: 8px;
  padding: 10px; border: 1px solid var(--line); border-radius: var(--r-lg);
  background: color-mix(in srgb, var(--surface) 94%, transparent);
  backdrop-filter: blur(10px); box-shadow: var(--sh-1, 0 1px 3px rgb(0 0 0 / .06));
}
.settings-search-row { display: flex; align-items: center; gap: 12px; min-width: 0; }
.settings-index-hint { margin-inline-start: auto; font-size: var(--fs-12, 12px); white-space: nowrap; }
.settings-tabs {
  display: flex; flex-wrap: nowrap; gap: 6px; min-width: 0;
  overflow-x: auto; overflow-y: hidden; padding: 2px 2px 4px;
  scroll-snap-type: x proximity; scrollbar-width: none;
  -webkit-overflow-scrolling: touch; overscroll-behavior-x: contain;
  mask-image: linear-gradient(to right, #000 calc(100% - 28px), transparent);
}
.settings-tabs::-webkit-scrollbar { display: none; }
.settings-tab {
  flex: none; scroll-snap-align: start; display: inline-flex; align-items: center;
  min-height: 38px; padding: 0 14px; white-space: nowrap;
  color: var(--ink-2); border: 1px solid var(--line); border-radius: 999px;
  background: var(--surface); font-size: var(--fs-13, 13px); font-weight: 600;
}
.settings-tab:hover { color: var(--acc); border-color: var(--acc); background: var(--acc-soft); text-decoration: none; }
.settings-tab.active { color: var(--on-acc); border-color: var(--acc-solid); background: var(--acc-solid); }
.settings-search { position: relative; flex: 1 1 320px; max-width: 460px; min-width: 0; }
@media (max-width: 640px) {
  .settings-index { top: 4px; padding: 8px; }
  .settings-search { max-width: none; }
  .settings-index-hint { display: none; }
  .settings-tab { min-height: 42px; padding: 0 13px; }
}
.settings-results {
  position: absolute; top: calc(100% + 6px); left: 0; z-index: 7;
  min-width: min(280px, 90vw); margin: 0; padding: 6px; list-style: none;
  border: 1px solid var(--line-strong); border-radius: var(--r-md);
  background: var(--surface); box-shadow: var(--sh-2);
}
.settings-results button {
  display: flex; align-items: center; width: 100%; min-height: 40px; padding: 0 10px;
  border: 0; border-radius: var(--r-sm); background: none; color: var(--ink-1);
  font: inherit; text-align: start; cursor: pointer;
}
.settings-results button:hover { background: var(--acc-soft); }
.settings-none { padding: 8px 10px; font-size: var(--fs-13, 13px); }
:global(.settings-flash) { animation: settings-flash 1.6s var(--ease-out, ease); }
@keyframes settings-flash {
  0%, 55% { background: var(--acc-soft); }
  100% { background: transparent; }
}
@media (prefers-reduced-motion: reduce) {
  :global(.settings-flash) { animation: none; outline: 2px solid var(--acc); outline-offset: -2px; }
}
.config-fields { min-inline-size: 0; padding: 0; margin: 0; border: 0; }
.config-fields > section + section { border-top: 1px solid var(--line); }
.save-bar {
  display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap;
  gap: 8px 14px; padding: 12px clamp(14px, 3vw, 26px); border-top: 1px solid var(--line);
}
.save-state { font-size: var(--fs-13, 13px); }
.save-state.dirty { color: var(--warn); font-weight: 600; }
.save-error { flex: 1 0 100%; }
@container (max-width: 380px) {
  .save-bar .inline-actions { flex: 1 0 100%; }
}
@media (pointer: coarse) {
  .settings-desk .btn, .settings-tab { min-height: 44px; }
}
</style>

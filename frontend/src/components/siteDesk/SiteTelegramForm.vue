<template>
  <section class="card panel sd-stack telegram-panel" aria-labelledby="site-telegram-heading">
    <header>
      <p class="eyebrow accent">PRIVATE NOTIFICATIONS</p>
      <h2 id="site-telegram-heading" class="section-title">Telegram 推送</h2>
      <p class="sd-note">绑定后，站点机器人只会向你的私聊推送归属期间收到的新短信，不推送历史短信或公开号码的短信。短信可能包含验证码，请勿转发。</p>
    </header>
    <p v-if="loading" class="sd-waiting" role="status"><span class="spin" aria-hidden="true" />正在读取推送状态…</p>
    <div v-else-if="!status" class="notice bad" role="alert"><Icon name="alert" :size="17" />无法读取推送状态。
      <AppButton size="sm" variant="outline" @click="load">重试</AppButton>
    </div>
    <template v-else>
      <div class="tg-current sd-toolbar">
        <div>
          <span class="pill" :class="verified ? 'ok' : hasBinding ? 'warn' : 'mute'">
            <Icon :name="verified ? 'checkCircle' : 'lock'" :size="15" />{{ verified ? '已验证' : hasBinding && status.bot_ready ? '需重新验证' : hasBinding ? '已暂停' : '未绑定' }}
          </span>
          <p v-if="hasBinding" class="tg-destination">{{ verified ? '接收私聊' : '已保存的私聊' }} <strong class="mono">{{ status.tg_chat_id }}</strong></p>
          <p v-else class="tg-destination">你尚未启用 Telegram 推送。</p>
        </div>
        <div class="sd-actions">
          <AppButton v-if="verified && status.bot_ready" variant="outline" size="sm" :loading="operation === 'test'" :disabled="busy" @click="test">
            <template #icon><Icon name="send" :size="15" /></template>发送测试消息
          </AppButton>
          <AppButton v-if="hasBinding" variant="ghost" size="sm" class="unbind-action" :disabled="busy" aria-haspopup="dialog" @click="confirmUnbind">解除绑定</AppButton>
          <AppButton v-if="!status.bot_ready" variant="outline" size="sm" :disabled="busy" @click="load">刷新状态</AppButton>
        </div>
      </div>
      <p v-if="!status.bot_ready" class="notice warn" role="status"><Icon name="info" :size="17" />站点机器人当前不可用，暂不能绑定、测试或推送。请联系管理员或稍后重试。</p>
      <template v-else>
        <ol class="tg-steps" aria-label="绑定步骤">
          <li :class="{ done: verified }"><span class="mono">1</span>打开机器人发 /start</li>
          <li :class="{ done: !!pending || verified }"><span class="mono">2</span>填 Chat ID 收绑定码</li>
          <li :class="{ done: verified }"><span class="mono">3</span>输入 8 位码完成验证</li>
        </ol>
        <div class="tg-instructions">
          <h3>{{ verified ? '更换接收私聊' : hasBinding ? '重新验证私聊' : '绑定你的私聊' }}</h3>
          <p>先打开站点机器人，点击「开始」或发送 <code class="mono">/start</code>，再输入你自己的数字 Chat ID。</p>
          <a v-if="botLink" :href="botLink" target="_blank" rel="noopener noreferrer" class="btn btn-outline btn-sm tg-link">
            <Icon name="external" :size="15" />打开站点机器人
          </a>
          <p v-else class="sd-note">站点未配置机器人的用户名链接，请向管理员确认要启动的机器人。</p>
          <p v-if="verified" class="sd-note">新的私聊验证成功之前，原来的绑定不会改变。</p>
        </div>
        <form v-if="!pending || expired" class="tg-form" @submit.prevent="requestCode">
          <div class="field">
            <label class="field-label" for="site-tg-chat">私聊 Chat ID</label>
            <AppInput v-model="chatId" input-id="site-tg-chat" mono inputmode="numeric" placeholder="例如 123456789"
              :maxlength="16" :disabled="busy" described-by="site-tg-chat-hint" required />
            <p id="site-tg-chat-hint" class="field-hint">仅接受正整数个人私聊 ID，不接受群组、频道或 @用户名。</p>
          </div>
          <p v-if="expired" class="notice warn" role="status"><Icon name="clock" :size="17" />上次的绑定码已过期，请重新发送。</p>
          <div class="sd-actions">
            <AppButton type="submit" variant="primary" :loading="operation === 'bind'" :disabled="busy || wait > 0">
              <template #icon><Icon name="send" :size="15" /></template>{{ wait ? `${wait} 秒后可重试` : pending ? '重新发送绑定码' : '发送绑定码' }}
            </AppButton>
          </div>
        </form>
        <form v-else class="tg-form" @submit.prevent="verify">
          <p class="notice info" role="status"><Icon name="message" :size="17" />请到 Telegram 私聊 <strong class="mono">{{ pending.chatId }}</strong> 查看 8 位绑定码。</p>
          <div class="field">
            <label class="field-label" for="site-tg-code">Telegram 绑定码</label>
            <AppInput v-model="code" input-id="site-tg-code" type="password" mono inputmode="numeric" autocomplete="one-time-code"
              :maxlength="8" :disabled="busy" described-by="site-tg-code-hint" required />
            <p id="site-tg-code-hint" class="field-hint">仅在 Telegram 中显示。{{ remaining > 0 ? `剩余 ${mmss(remaining)}` : '请尽快输入。' }}</p>
          </div>
          <div class="sd-actions">
            <AppButton type="submit" variant="primary" :loading="operation === 'verify'" :disabled="busy || wait > 0">
              {{ wait ? `${wait} 秒后可重试` : '验证并绑定' }}
            </AppButton>
            <AppButton variant="ghost" :disabled="busy" @click="editDestination">更改 Chat ID / 重发</AppButton>
          </div>
        </form>
      </template>
      <p v-if="feedback" ref="feedbackElement" tabindex="-1" class="notice" :class="feedback.tone" :role="feedback.tone === 'bad' ? 'alert' : 'status'">{{ feedback.text }}</p>
    </template>

    <AppModal :model-value="unbindOpen" title="解除 Telegram 绑定？" :close-on-backdrop="false" @update:model-value="closeUnbind">
      <p>解除后，站点不再向当前私聊推送或发送测试消息。已发送的消息不会从 Telegram 中删除。</p>
      <p v-if="unbindError" class="notice bad" role="alert">{{ unbindError }}</p>
      <template #footer>
        <AppButton variant="ghost" :disabled="busy" @click="closeUnbind(false)">保留绑定</AppButton>
        <AppButton variant="danger" :loading="operation === 'unbind'" @click="unbind">确认解除绑定</AppButton>
      </template>
    </AppModal>
  </section>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import AppModal from '@/components/AppModal.vue'
import Icon from '@/components/Icon.vue'
import { apiDelete, apiGet, apiPost, ApiError } from '@/api/client'
import type { SiteTelegram, SiteTelegramBindResult } from '@/api/siteTypes'
import { cooldownSeconds, refreshDeadline } from '@/utils/refresh'
import { mmss } from '@/utils/time'
import { useClock } from '@/utils/useClock'

const emit = defineEmits<{ fail: [error: unknown] }>()
const path = '/site/me/telegram'
const status = ref<SiteTelegram | null>(null)
const loading = ref(true)
const operation = ref<'bind' | 'verify' | 'unbind' | 'test' | null>(null)
const feedback = ref<{ tone: 'ok' | 'bad'; text: string } | null>(null)
const feedbackElement = ref<HTMLElement | null>(null)
const unbindOpen = ref(false)
const unbindError = ref('')
const chatId = ref('')
const code = ref('')
const pending = ref<{ chatId: string; until: number } | null>(null)
const waitUntil = ref(0)
const clock = useClock()
const remaining = computed(() => cooldownSeconds(pending.value?.until ?? 0, clock.value))
const wait = computed(() => cooldownSeconds(waitUntil.value, clock.value))
const expired = computed(() => pending.value !== null && remaining.value === 0)
const busy = computed(() => loading.value || operation.value !== null)
const hasBinding = computed(() => !!status.value?.tg_chat_id)
const verified = computed(() => !!status.value?.verified && hasBinding.value)
const botLink = computed(() => {
  const name = status.value?.bot_username
  return name && /^[A-Za-z][A-Za-z0-9_]{4,31}$/.test(name) ? `https://t.me/${name}` : ''
})
let live = true

function clearChallenge() { pending.value = null; code.value = '' }
function reject(err: unknown, fallback: string) {
  emit('fail', err)
  if (err instanceof ApiError && err.status === 429) {
    if (operation.value === 'bind' || operation.value === 'verify') {
      waitUntil.value = refreshDeadline(waitUntil.value, err.retryAfter ?? 30, Date.now())
    }
    return '请求过于频繁，请稍后重试。'
  }
  return fallback
}
function showError(text: string) { feedback.value = { tone: 'bad', text } }
async function load() {
  if (operation.value) return
  loading.value = true
  feedback.value = null
  try {
    const data = await apiGet<SiteTelegram>(path)
    if (live) status.value = data
  } catch (err) {
    if (!live) return
    if (status.value) showError(reject(err, '暂时无法刷新推送状态。'))
    else emit('fail', err)
  } finally { loading.value = false }
}
async function requestCode() {
  if (busy.value || Date.now() < waitUntil.value || !status.value?.bot_ready) return
  const destination = chatId.value.trim()
  feedback.value = null
  if (!/^[1-9]\d{0,15}$/.test(destination) || Number(destination) > 2 ** 52 - 1) {
    showError('请输入有效的正整数私聊 Chat ID（最多 16 位）。')
    return
  }
  if (verified.value && destination === status.value.tg_chat_id) {
    showError('这个私聊已验证，可以直接发送测试消息。')
    return
  }
  operation.value = 'bind'
  clearChallenge()
  try {
    const response = await apiPost<SiteTelegramBindResult>(`${path}/bind`, { chat_id: destination })
    if (!live) return
    const until = refreshDeadline(0, response.expires_in, Date.now())
    if (!until) { showError('暂时无法确认绑定码的有效期，请重新发送。'); return }
    pending.value = { chatId: destination, until }
  } catch (err) {
    if (live) showError(reject(err, '无法发送绑定码。请确认已经启动站点机器人，并核对私聊 Chat ID。'))
  } finally { operation.value = null }
  if (live && pending.value) {
    await nextTick()
    document.getElementById('site-tg-code')?.focus()
  }
}
async function editDestination() {
  if (busy.value) return
  clearChallenge()
  feedback.value = null
  await nextTick()
  document.getElementById('site-tg-chat')?.focus()
}
async function verify() {
  if (busy.value || Date.now() < waitUntil.value || !pending.value || !status.value?.bot_ready) return
  feedback.value = null
  if (Date.now() >= pending.value.until) { code.value = ''; showError('绑定码已过期，请重新发送。'); return }
  const submitted = code.value.trim()
  if (!/^\d{8}$/.test(submitted)) { showError('请输入 Telegram 私聊收到的 8 位数字绑定码。'); return }
  operation.value = 'verify'
  let updated = false
  try {
    const data = await apiPost<SiteTelegram>(`${path}/verify`, { code: submitted })
    if (!live) return
    status.value = data
    if (!data.verified || !data.tg_chat_id) { showError('未能确认绑定，请重新获取绑定码。'); clearChallenge(); return }
    chatId.value = ''
    clearChallenge()
    updated = true
    feedback.value = { tone: 'ok', text: '已绑定私聊。之后收到的新私有短信会推送到该私聊。' }
  } catch (err) {
    if (!live) return
    let text = '无法验证绑定码。请确认使用最新的 8 位码，必要时重新发送。'
    if (err instanceof ApiError) {
      if (err.code === 'BIND_EXPIRED') { clearChallenge(); text = '绑定码已失效，请重新发送。' }
      else if (err.code === 'BIND_CODE_INVALID') text = '绑定码不正确，请核对 Telegram 私聊里的最新消息。'
      else if (err.code === 'CHAT_IN_USE') { clearChallenge(); text = '此私聊已绑定另一站点账号，请先解除原绑定或更换 Chat ID。' }
    }
    showError(reject(err, text))
  } finally { code.value = ''; operation.value = null }
  if (updated && live) { await nextTick(); feedbackElement.value?.focus({ preventScroll: true }) }
}
function confirmUnbind() {
  feedback.value = null
  unbindError.value = ''
  unbindOpen.value = true
}
function closeUnbind(open: boolean) { if (!open && !busy.value) unbindOpen.value = false }
async function unbind() {
  if (busy.value || !hasBinding.value || !unbindOpen.value) return
  operation.value = 'unbind'
  unbindError.value = ''
  let done = false
  try {
    const data = await apiDelete<SiteTelegram>(path)
    if (!live) return
    if (data.verified || data.tg_chat_id) { unbindError.value = '站点仍显示已绑定，请稍后重试。'; return }
    status.value = data
    clearChallenge()
    chatId.value = ''
    unbindOpen.value = false
    done = true
    feedback.value = { tone: 'ok', text: 'Telegram 已解除绑定，不再推送私有短信。' }
  } catch (err) {
    if (live) unbindError.value = reject(err, '无法确认已解除绑定，请重试。')
  } finally { operation.value = null }
  if (done && live) { await nextTick(); feedbackElement.value?.focus({ preventScroll: true }) }
}
async function test() {
  if (busy.value || !verified.value || !status.value?.bot_ready) return
  operation.value = 'test'
  feedback.value = null
  try {
    const result = await apiPost<{ sent: boolean }>(`${path}/test`)
    if (live) feedback.value = result.sent ? { tone: 'ok', text: '测试消息已发送到已验证的私聊，不含短信内容。' }
      : { tone: 'bad', text: '测试消息未发出，请确认没有屏蔽站点机器人。' }
  } catch (err) {
    if (live) showError(reject(err, '发送测试失败，请确认没有屏蔽站点机器人。'))
  } finally { operation.value = null }
}
watch(expired, (value) => { if (value) code.value = '' })
onMounted(load)
onBeforeUnmount(() => { live = false; clearChallenge() })
</script>

<style scoped>
.telegram-panel { max-width: 780px; overflow-wrap: anywhere; }
.telegram-panel header { padding-bottom: 11px; border-bottom: 1px solid var(--line); }
.telegram-panel h2 { margin: 3px 0 5px; }
.tg-current {
  padding: 14px; border: 1px solid var(--line); border-radius: var(--r-lg);
  background: radial-gradient(300px 140px at 100% -40%, var(--acc-soft), transparent 65%), var(--muted-surface);
}
.tg-steps { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; }
.tg-steps li {
  display: flex; align-items: center; gap: 8px; min-width: 0; padding: 9px 11px;
  border: 1px dashed var(--line-strong); border-radius: var(--r-md); color: var(--ink-3);
  font-size: var(--fs-12); line-height: 1.35; overflow-wrap: anywhere;
}
.tg-steps li span {
  display: grid; place-items: center; width: 24px; height: 24px; flex: none; border-radius: 50%;
  border: 1px solid var(--line-strong); font-size: var(--fs-11); font-weight: 750;
}
.tg-steps li.done { border-style: solid; border-color: var(--acc-line); color: var(--acc); background: var(--acc-soft-2); }
.tg-steps li.done span { color: var(--on-acc); background: var(--acc); border-color: var(--acc); }
@media (max-width: 560px) { .tg-steps { grid-template-columns: minmax(0, 1fr); } }
.tg-destination { margin-top: 5px; }
.tg-instructions { display: grid; justify-items: start; gap: 6px; min-width: 0; }
.tg-instructions h3 { font-size: var(--fs-16); }
.tg-link { color: var(--acc); }
.tg-form { display: grid; gap: var(--sp-3); max-width: 460px; }
.unbind-action { color: var(--bad); }
</style>

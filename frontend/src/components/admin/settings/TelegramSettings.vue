<template>
  <DeskSettingsSection section-id="settings-telegram" index="01 / NOTIFICATIONS" title="Telegram 推送" description="站点用户验证私聊后可用同一个机器人接收私有短信；管理员的接收范围单独设置。">
    <div class="switch-field tg-switch">
      <div><strong>启用站点 Telegram 机器人</strong><p class="faint hint">总开关关闭时，站点用户和管理员都不会收到推送。</p></div>
      <AppSwitch v-model="form.tg_enabled" ariaLabel="启用站点 Telegram 机器人" />
    </div>
    <div class="form-grid tg-grid">
      <div class="settings-field">
        <label class="field-label" for="settings-tg-token">站点 Bot Token</label>
        <AppInput v-model="form.tg_bot_token" input-id="settings-tg-token" type="password" mono :maxlength="255"
          :placeholder="savedBotTokenMask ? '留空保留已保存的 Token' : '输入 Bot Token'" described-by="settings-tg-token-hint" />
        <p id="settings-tg-token-hint" class="field-hint">
          <template v-if="savedBotTokenMask">已保存：<code class="mono">{{ savedBotTokenMask }}</code>。留空不改。</template>
          <template v-else>凭据只在管理员设置中填写，保存后仅显示脱敏值。</template>
        </p>
      </div>
      <div class="settings-field">
        <label class="field-label" for="settings-tg-username">机器人用户名 <span class="faint">（选填）</span></label>
        <AppInput v-model="form.tg_bot_username" input-id="settings-tg-username" mono placeholder="例如 signal_desk_bot" :maxlength="32"
          described-by="settings-tg-username-hint" />
        <p id="settings-tg-username-hint" class="field-hint">不加 @。用于为站点用户提供打开机器人的链接。</p>
        <a v-if="telegramBotLink" class="btn btn-ghost btn-sm tg-reference" :href="telegramBotLink" target="_blank" rel="noopener noreferrer">
          <Icon name="external" :size="14" />打开机器人
        </a>
      </div>
      <div class="settings-field form-wide">
        <label class="field-label" for="settings-tg-admin-chat">管理员接收 Chat ID</label>
        <AppInput v-model="form.tg_chat_id" input-id="settings-tg-admin-chat" mono placeholder="例如 -1001234567890" :maxlength="64"
          described-by="settings-tg-admin-chat-hint" />
        <p id="settings-tg-admin-chat-hint" class="field-hint">管理员日报、选定号码的短信和测试消息会送到这里。可填数字会话 ID，或以 @ 开头的频道名。站点用户的私聊绑定不使用此值。</p>
      </div>
    </div>
    <div class="switch-field tg-switch">
      <div><strong>发送管理员日报</strong><p class="faint hint">每天 09:00（上海时间）发送前一日的汇总。</p></div>
      <AppSwitch v-model="form.tg_daily_report" ariaLabel="发送管理员日报" />
    </div>
    <div class="settings-field">
      <label class="field-label" for="settings-tg-number-ids">推送给管理员的私有号码 #ID</label>
      <textarea id="settings-tg-number-ids" v-model="form.tg_sms_number_ids" class="tg-id-input mono" rows="2"
        placeholder="例如 #12, #34" autocomplete="off" spellcheck="false" aria-describedby="settings-tg-number-ids-hint"
        :aria-invalid="smsNumberIds === null || undefined" />
      <p id="settings-tg-number-ids-hint" class="field-hint">填号码清单中的 #ID，不是电话号码。用逗号或空格隔开，最多 200 个；留空则不向管理员推送任何短信。</p>
      <p v-if="smsNumberIds === null" class="field-hint tg-invalid">请输入有效的正整数 #ID，最多 200 个。</p>
      <p class="faint hint">可明确选入已兑换的私有号码。无论是否填入 #ID，公开号码都不会推送。</p>
      <RouterLink to="/admin/numbers" class="btn btn-ghost btn-sm tg-reference"><Icon name="phone" :size="14" />到号码清单查看 #ID</RouterLink>
    </div>
    <div class="inline-actions">
      <AppButton size="sm" variant="outline" :loading="testing" :disabled="!canTestTelegram || saving" @click="$emit('test')">
        <template #icon><Icon name="send" :size="15" /></template>发送测试
      </AppButton>
      <p class="faint hint">{{ canTestTelegram ? '使用已保存的设置，向管理员会话发送一条不含短信内容的测试消息。' : '先保存已启用的机器人、Bot Token 和管理员 Chat ID，再发送测试。' }}</p>
    </div>
    <p v-if="testResult" class="notice" :class="testTone" :role="testTone === 'bad' ? 'alert' : 'status'">{{ testResult }}</p>
  </DeskSettingsSection>
</template>

<script setup lang="ts">
import { RouterLink } from 'vue-router'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import AppSwitch from '@/components/AppSwitch.vue'
import Icon from '@/components/Icon.vue'
import DeskSettingsSection from '@/components/admin/DeskSettingsSection.vue'
import type { SettingsForm } from '@/utils/settingsForm'

defineProps<{
  form: SettingsForm
  savedBotTokenMask: string
  telegramBotLink: string
  smsNumberIds: number[] | null
  canTestTelegram: boolean
  testing: boolean
  saving: boolean
  testResult: string
  testTone: 'ok' | 'bad'
}>()
defineEmits<{ test: [] }>()
</script>

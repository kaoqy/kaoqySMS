<template>
  <DeskSettingsSection section-id="settings-mcp" index="08 / AGENT ACCESS" title="MCP 与接口" description="允许站点用户创建 API Key，让 Agent 通过 MCP 读取自己名下的号码和验证码。">
    <div class="switch-field tg-switch">
      <div><strong>启用 MCP 接入</strong><p class="faint hint">关闭后 <code class="mono">/api/mcp</code> 立即拒绝所有请求，用户 Key 保留但不可用。</p></div>
      <AppSwitch v-model="form.mcp_enabled" ariaLabel="启用 MCP 接入" />
    </div>
    <div class="form-grid">
      <div class="settings-field"><span>每个 Key 每分钟刷新</span><AppNumber v-model="form.mcp_refresh_limit" :min="1" :max="60" suffix="次" ariaLabel="MCP 每分钟刷新次数" /></div>
      <div class="settings-field"><span>同一号码刷新间隔</span><AppNumber v-model="form.mcp_refresh_interval" :min="3" :max="120" suffix="秒" ariaLabel="同号刷新间隔（秒）" /></div>
      <div class="settings-field"><span>每个用户 Key 上限</span><AppNumber v-model="form.site_api_key_limit" :min="1" :max="50" suffix="个" ariaLabel="每个用户 API Key 上限" /></div>
    </div>
    <p class="faint hint">即时刷新会直接请求上游一次，并让该号码的后台轮询从当前时刻重新计时；仍共享上游节流。</p>
    <div class="switch-field">
      <div><strong>每日真实续费提醒</strong><p class="faint hint">每天 09:10（上海时间）汇总用户使用期已超过上游服务期的号码；用户续期时也会即时提醒。</p></div>
      <AppSwitch v-model="form.renewal_reminder_enabled" ariaLabel="发送每日真实续费提醒" />
    </div>
  </DeskSettingsSection>
</template>

<script setup lang="ts">
import AppNumber from '@/components/AppNumber.vue'
import AppSwitch from '@/components/AppSwitch.vue'
import DeskSettingsSection from '@/components/admin/DeskSettingsSection.vue'
import type { SettingsForm } from '@/utils/settingsForm'

defineProps<{ form: SettingsForm }>()
</script>

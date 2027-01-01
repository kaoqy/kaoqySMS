<template>
  <DeskSettingsSection section-id="settings-register" index="03 / REGISTRATION" title="注册限制" description="限制站点账号的注册速度，降低批量注册风险。">
    <div class="form-grid">
      <div class="settings-field"><span>每日注册上限</span><AppNumber v-model="form.site_register_daily_limit" :min="0" :max="100000" suffix="个" ariaLabel="每日注册上限，0 表示不限制" /></div>
      <div class="settings-field"><span>每小时注册上限</span><AppNumber v-model="form.site_register_hourly_limit" :min="0" :max="100000" suffix="个" ariaLabel="每小时注册上限，0 表示不限制" /></div>
    </div>
    <p class="faint hint">0 表示不限制。每日按上海自然日计算，每小时为最近 60 分钟滚动窗口；达到上限后返回 429。</p>
  </DeskSettingsSection>
  <DeskSettingsSection section-id="settings-turnstile" index="04 / TURNSTILE" title="Turnstile 人机验证" description="在站点登录与注册表单启用 Turnstile 人机验证。">
    <div class="switch-field">
      <div><strong>启用 Turnstile 人机验证</strong><p class="faint hint">开启后，站点登录与注册必须通过 Turnstile 校验；管理员登录、MCP 与号码接口不受影响。</p></div>
      <AppSwitch v-model="form.cf_turnstile_enabled" ariaLabel="启用 Turnstile 人机验证" />
    </div>
    <div class="form-grid">
      <div class="settings-field"><span>Site Key</span><AppInput v-model="form.cf_turnstile_site_key" mono placeholder="0x4AAAAAAA…" ariaLabel="Turnstile Site Key" /></div>
      <div class="settings-field"><span>Secret Key</span><AppInput v-model="form.cf_turnstile_secret" type="password" mono :placeholder="secretsSet.cf_turnstile_secret ? '已设置，留空不变' : '输入 Secret Key'" ariaLabel="Turnstile Secret Key" /></div>
    </div>
    <p class="faint hint">在 Cloudflare 控制台 → Turnstile 添加站点后获取密钥；Secret Key 加密保存且不回显。</p>
  </DeskSettingsSection>
  <DeskSettingsSection section-id="settings-mail" index="05 / MAIL SERVICE" title="邮箱服务" description="配置现有账号注册任务所使用的邮箱服务。">
    <div class="form-grid">
      <div class="settings-field"><span>服务提供方</span><AppSelect v-model="form.mail_provider" :options="providerOptions" ariaLabel="邮箱服务提供方" /></div>
      <div class="settings-field"><span>邮箱域名</span><AppInput v-model="form.mail_domain" mono ariaLabel="邮箱域名" /></div>
      <div class="settings-field form-wide"><span>接口地址</span><AppInput v-model="form.mail_base" mono ariaLabel="temp-mail 接口地址" /></div>
      <div class="settings-field form-wide"><span>管理员密码</span><AppInput v-model="form.mail_admin_password" type="password" :placeholder="secretsSet.mail_admin_password ? '已设置，留空不变' : '输入管理员密码'" ariaLabel="temp-mail 管理员密码" /></div>
    </div>
    <p class="faint hint">已保存的凭据不会在这里回显，留空会保留原值。</p>
  </DeskSettingsSection>
</template>

<script setup lang="ts">
import AppInput from '@/components/AppInput.vue'
import AppNumber from '@/components/AppNumber.vue'
import AppSelect from '@/components/AppSelect.vue'
import AppSwitch from '@/components/AppSwitch.vue'
import DeskSettingsSection from '@/components/admin/DeskSettingsSection.vue'
import { providerOptions, type SecretsSet, type SettingsForm } from '@/utils/settingsForm'

defineProps<{ form: SettingsForm; secretsSet: SecretsSet }>()
</script>

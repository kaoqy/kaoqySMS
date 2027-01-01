<template>
  <DeskSettingsSection section-id="settings-oauth" index="02 / SIGN IN" title="NodeLoc 登录" description="用 NodeLoc 账号登录站点；首次登录会要求设置本站密码。">
    <div class="switch-field tg-switch">
      <div><strong>启用 NodeLoc OAuth2 / OIDC</strong><p class="faint hint">关闭后，已有站点密码仍可登录；不会影响管理员账号。</p></div>
      <AppSwitch v-model="form.nodeloc_oauth_enabled" ariaLabel="启用 NodeLoc 登录" />
    </div>
    <div class="form-grid">
      <div class="settings-field form-wide">
        <label class="field-label" for="settings-oauth-issuer">Issuer</label>
        <AppInput v-model="form.nodeloc_oauth_issuer" input-id="settings-oauth-issuer" mono placeholder="https://www.nodeloc.com" ariaLabel="NodeLoc OAuth Issuer" />
        <p class="field-hint">NodeLoc 站点根地址，必须使用 HTTPS。</p>
      </div>
      <div class="settings-field">
        <label class="field-label" for="settings-oauth-client-id">Client ID</label>
        <AppInput v-model="form.nodeloc_oauth_client_id" input-id="settings-oauth-client-id" mono :maxlength="128" ariaLabel="NodeLoc OAuth Client ID" />
      </div>
      <div class="settings-field">
        <label class="field-label" for="settings-oauth-client-secret">Client Secret</label>
        <AppInput v-model="form.nodeloc_oauth_client_secret" input-id="settings-oauth-client-secret" type="password" mono
          :placeholder="secretSet ? '已设置，留空不变' : '输入 Client Secret'" ariaLabel="NodeLoc OAuth Client Secret" />
        <p class="field-hint">仅在服务端使用，保存后不回显完整值。</p>
      </div>
      <div class="settings-field form-wide">
        <label class="field-label" for="settings-oauth-scopes">Scopes</label>
        <AppInput v-model="form.nodeloc_oauth_scopes" input-id="settings-oauth-scopes" mono placeholder="openid profile email" ariaLabel="NodeLoc OAuth Scopes" />
        <p class="field-hint">至少包含 <code class="mono">openid</code>；获取邮箱需加入 <code class="mono">email</code>。</p>
      </div>
      <div class="settings-field form-wide">
        <label class="field-label" for="settings-site-base">站点公开地址（推荐填写）</label>
        <AppInput v-model="form.public_base_url" input-id="settings-site-base" mono
          placeholder="https://sms.example.com" ariaLabel="站点公开地址" described-by="settings-site-base-hint" />
        <p id="settings-site-base-hint" class="field-hint">
          用于生成 OAuth 回调、邮件链接等对外地址。反向代理后若后台显示 http://127.0.0.1，
          填这里即可消除「回调地址不符」。留空则使用当前请求地址。
        </p>
      </div>
      <div class="settings-field form-wide">
        <label class="field-label" for="settings-oauth-redirect">回调地址（选填）</label>
        <AppInput v-model="form.nodeloc_oauth_redirect_uri" input-id="settings-oauth-redirect" mono
          placeholder="留空时使用当前站点的 /api/site/oauth/nodeloc/callback" ariaLabel="NodeLoc OAuth 回调地址" />
        <p class="field-hint">必须与 NodeLoc 开放登录应用登记的地址完全一致。服务端实际使用：<code class="mono oauth-callback">{{ serverCallback || oauthCallback }}</code></p>
        <p v-if="callbackInsecure" class="field-hint oauth-warning" role="alert">
          服务端当前生成的是 http 回调。NodeLoc 通常要求 https：请在上方填写「站点公开地址」，或让反向代理传递 X-Forwarded-Proto。
        </p>
      </div>
    </div>
    <p class="faint hint">先在 NodeLoc「开放登录」应用登记回调地址，再把 Client ID 和 Secret 填到这里。不要使用他人应用或分享 Secret。</p>
    <p class="faint hint"><a class="oauth-app-link" href="https://www.nodeloc.com/oauth/apps" target="_blank" rel="noopener noreferrer">打开 NodeLoc 开放登录应用管理 <Icon name="external" :size="13" /></a></p>
  </DeskSettingsSection>
</template>

<script setup lang="ts">
import AppInput from '@/components/AppInput.vue'
import AppSwitch from '@/components/AppSwitch.vue'
import Icon from '@/components/Icon.vue'
import DeskSettingsSection from '@/components/admin/DeskSettingsSection.vue'
import type { SettingsForm } from '@/utils/settingsForm'

defineProps<{
  form: SettingsForm
  secretSet: boolean
  serverCallback: string
  oauthCallback: string
  callbackInsecure: boolean
}>()
</script>

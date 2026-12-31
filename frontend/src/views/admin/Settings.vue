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
        <a href="#settings-telegram">Telegram 推送</a>
        <a href="#settings-oauth">NodeLoc 登录</a>
        <a href="#settings-register">注册限制</a>
        <a href="#settings-turnstile">CF 旋转门</a>
        <a href="#settings-mail">邮箱服务</a>
        <a href="#settings-schedule">轮询与保活</a>
        <a href="#settings-upstream">上游参数</a>
        <a href="#settings-mcp">MCP 与接口</a>
        <a href="#settings-password">管理员密码</a>
      </nav>

      <form class="settings-sheet config-form" aria-label="系统配置" @submit.prevent="save">
        <fieldset class="config-fields" :disabled="saving">
          <DeskSettingsSection section-id="settings-telegram" index="01 / NOTIFICATIONS" title="Telegram 推送" description="站点用户验证私聊后可用同一个机器人接收私人短信；管理员的接收范围单独设置。">
            <div class="switch-field tg-switch">
              <div><strong>启用站点 Telegram 机器人</strong><p class="faint hint">总开关关闭时，站点用户和管理员都不会收到推送。</p></div>
              <AppSwitch v-model="f.tg_enabled" ariaLabel="启用站点 Telegram 机器人" />
            </div>
            <div class="form-grid tg-grid">
              <div class="settings-field">
                <label class="field-label" for="settings-tg-token">站点 Bot Token</label>
                <AppInput v-model="f.tg_bot_token" input-id="settings-tg-token" type="password" mono :maxlength="255"
                  :placeholder="savedBotTokenMask ? '留空保留已保存的 Token' : '输入 Bot Token'" described-by="settings-tg-token-hint" />
                <p id="settings-tg-token-hint" class="field-hint">
                  <template v-if="savedBotTokenMask">已保存：<code class="mono">{{ savedBotTokenMask }}</code>。留空不改。</template>
                  <template v-else>凭据只在管理员设置中填写，保存后仅显示脱敏值。</template>
                </p>
              </div>
              <div class="settings-field">
                <label class="field-label" for="settings-tg-username">机器人用户名 <span class="faint">（选填）</span></label>
                <AppInput v-model="f.tg_bot_username" input-id="settings-tg-username" mono placeholder="例如 signal_desk_bot" :maxlength="32"
                  described-by="settings-tg-username-hint" />
                <p id="settings-tg-username-hint" class="field-hint">不加 @。用于为站点用户提供打开机器人的链接。</p>
                <a v-if="telegramBotLink" class="btn btn-ghost btn-sm tg-reference" :href="telegramBotLink" target="_blank" rel="noopener noreferrer">
                  <Icon name="external" :size="14" />打开机器人
                </a>
              </div>
              <div class="settings-field form-wide">
                <label class="field-label" for="settings-tg-admin-chat">管理员接收 Chat ID</label>
                <AppInput v-model="f.tg_chat_id" input-id="settings-tg-admin-chat" mono placeholder="例如 -1001234567890" :maxlength="64"
                  described-by="settings-tg-admin-chat-hint" />
                <p id="settings-tg-admin-chat-hint" class="field-hint">管理员日报、选定号码的短信和测试消息会送到这里。可填数字会话 ID，或以 @ 开头的频道名。站点用户的私聊绑定不使用此值。</p>
              </div>
            </div>
            <div class="switch-field tg-switch">
              <div><strong>发送管理员日报</strong><p class="faint hint">每天 09:00（上海时间）发送前一日的汇总。</p></div>
              <AppSwitch v-model="f.tg_daily_report" ariaLabel="发送管理员日报" />
            </div>
            <div class="settings-field">
              <label class="field-label" for="settings-tg-number-ids">推送给管理员的私人号码 #ID</label>
              <textarea id="settings-tg-number-ids" v-model="f.tg_sms_number_ids" class="tg-id-input mono" rows="2"
                placeholder="例如 #12, #34" autocomplete="off" spellcheck="false" aria-describedby="settings-tg-number-ids-hint"
                :aria-invalid="smsNumberIds === null || undefined" />
              <p id="settings-tg-number-ids-hint" class="field-hint">填号码清单中的 #ID，不是电话号码。用逗号或空格隔开，最多 200 个；留空则不向管理员推送任何短信。</p>
              <p v-if="smsNumberIds === null" class="field-hint tg-invalid">请输入有效的正整数 #ID，最多 200 个。</p>
              <p class="faint hint">可明确选入已兑换的私人号码。无论是否填入 #ID，公开号码都不会推送。</p>
              <RouterLink to="/admin/numbers" class="btn btn-ghost btn-sm tg-reference"><Icon name="phone" :size="14" />到号码清单查看 #ID</RouterLink>
            </div>
            <div class="inline-actions">
              <AppButton size="sm" variant="outline" :loading="testing" :disabled="!canTestTelegram || saving" @click="testTg">
                <template #icon><Icon name="send" :size="15" /></template>发送测试
              </AppButton>
              <p class="faint hint">{{ canTestTelegram ? '使用已保存的设置，向管理员会话发送一条不含短信内容的测试消息。' : '先保存已启用的机器人、Bot Token 和管理员 Chat ID，再发送测试。' }}</p>
            </div>
            <p v-if="testResult" class="notice" :class="testTone" :role="testTone === 'bad' ? 'alert' : 'status'">{{ testResult }}</p>
          </DeskSettingsSection>

          <DeskSettingsSection section-id="settings-oauth" index="02 / SIGN IN" title="NodeLoc 登录" description="用 NodeLoc 账号登录站点；首次登录会要求设置本站密码。">
            <div class="switch-field tg-switch">
              <div><strong>启用 NodeLoc OAuth2 / OIDC</strong><p class="faint hint">关闭后，已有站点密码仍可登录；不会影响管理员账号。</p></div>
              <AppSwitch v-model="f.nodeloc_oauth_enabled" ariaLabel="启用 NodeLoc 登录" />
            </div>
            <div class="form-grid">
              <div class="settings-field form-wide">
                <label class="field-label" for="settings-oauth-issuer">Issuer</label>
                <AppInput v-model="f.nodeloc_oauth_issuer" input-id="settings-oauth-issuer" mono placeholder="https://www.nodeloc.com" ariaLabel="NodeLoc OAuth Issuer" />
                <p class="field-hint">NodeLoc 站点根地址，必须使用 HTTPS。</p>
              </div>
              <div class="settings-field">
                <label class="field-label" for="settings-oauth-client-id">Client ID</label>
                <AppInput v-model="f.nodeloc_oauth_client_id" input-id="settings-oauth-client-id" mono :maxlength="128" ariaLabel="NodeLoc OAuth Client ID" />
              </div>
              <div class="settings-field">
                <label class="field-label" for="settings-oauth-client-secret">Client Secret</label>
                <AppInput v-model="f.nodeloc_oauth_client_secret" input-id="settings-oauth-client-secret" type="password" mono
                  :placeholder="secretsSet.nodeloc_oauth_client_secret ? '已设置，留空不变' : '输入 Client Secret'" ariaLabel="NodeLoc OAuth Client Secret" />
                <p class="field-hint">仅在服务端使用，保存后不回显完整值。</p>
              </div>
              <div class="settings-field form-wide">
                <label class="field-label" for="settings-oauth-scopes">Scopes</label>
                <AppInput v-model="f.nodeloc_oauth_scopes" input-id="settings-oauth-scopes" mono placeholder="openid profile email" ariaLabel="NodeLoc OAuth Scopes" />
                <p class="field-hint">至少包含 <code class="mono">openid</code>；获取邮箱需加入 <code class="mono">email</code>。</p>
              </div>
              <div class="settings-field form-wide">
                <label class="field-label" for="settings-site-base">站点公开地址（推荐填写）</label>
                <AppInput v-model="f.public_base_url" input-id="settings-site-base" mono
                  placeholder="https://sms.example.com" ariaLabel="站点公开地址" described-by="settings-site-base-hint" />
                <p id="settings-site-base-hint" class="field-hint">
                  用于生成 OAuth 回调、邮件链接等对外地址。反向代理后若后台显示 http://127.0.0.1，
                  填这里即可消除「回调地址不符」。留空则使用当前请求地址。
                </p>
              </div>
              <div class="settings-field form-wide">
                <label class="field-label" for="settings-oauth-redirect">回调地址（可选）</label>
                <AppInput v-model="f.nodeloc_oauth_redirect_uri" input-id="settings-oauth-redirect" mono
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

          <DeskSettingsSection section-id="settings-register" index="03 / REGISTRATION" title="注册限制" description="限制站点账号的注册速度，降低批量注册风险。">
            <div class="form-grid">
              <div class="settings-field"><span>每日注册上限</span><AppNumber v-model="f.site_register_daily_limit" :min="0" :max="100000" suffix="个" ariaLabel="每日注册上限，0 表示不限制" /></div>
              <div class="settings-field"><span>每小时注册上限</span><AppNumber v-model="f.site_register_hourly_limit" :min="0" :max="100000" suffix="个" ariaLabel="每小时注册上限，0 表示不限制" /></div>
            </div>
            <p class="faint hint">0 表示不限制。每日按上海自然日计算，每小时为最近 60 分钟滚动窗口；达到上限后返回 429。</p>
          </DeskSettingsSection>

          <DeskSettingsSection section-id="settings-turnstile" index="04 / TURNSTILE" title="Cloudflare 旋转门" description="在站点登录与注册表单启用 Cloudflare Turnstile 人机验证。">
            <div class="switch-field">
              <div><strong>启用 Cloudflare Turnstile</strong><p class="faint hint">开启后，站点登录与注册必须通过 Turnstile 校验；管理员登录、MCP 与号码接口不受影响。</p></div>
              <AppSwitch v-model="f.cf_turnstile_enabled" ariaLabel="启用 Cloudflare Turnstile" />
            </div>
            <div class="form-grid">
              <div class="settings-field"><span>Site Key</span><AppInput v-model="f.cf_turnstile_site_key" mono placeholder="0x4AAAAAAA…" ariaLabel="Turnstile Site Key" /></div>
              <div class="settings-field"><span>Secret Key</span><AppInput v-model="f.cf_turnstile_secret" type="password" mono :placeholder="secretsSet.cf_turnstile_secret ? '已设置，留空不变' : '输入 Secret Key'" ariaLabel="Turnstile Secret Key" /></div>
            </div>
            <p class="faint hint">在 Cloudflare 控制台 → Turnstile 添加站点后获取密钥；Secret Key 加密保存且不回显。</p>
          </DeskSettingsSection>

          <DeskSettingsSection section-id="settings-mail" index="05 / MAIL SERVICE" title="邮箱服务" description="配置现有账号注册任务所使用的邮箱服务。">
            <div class="form-grid">
              <div class="settings-field"><span>服务提供方</span><AppSelect v-model="f.mail_provider" :options="providerOptions" ariaLabel="邮箱服务提供方" /></div>
              <div class="settings-field"><span>邮箱域名</span><AppInput v-model="f.mail_domain" mono ariaLabel="邮箱域名" /></div>
              <div class="settings-field form-wide"><span>接口地址</span><AppInput v-model="f.mail_base" mono ariaLabel="temp-mail 接口地址" /></div>
              <div class="settings-field form-wide"><span>管理员密码</span><AppInput v-model="f.mail_admin_password" type="password" :placeholder="secretsSet.mail_admin_password ? '已设置，留空不变' : '输入管理员密码'" ariaLabel="temp-mail 管理员密码" /></div>
            </div>
            <p class="faint hint">已保存的凭据不会在这里回显，留空会保留原值。</p>
          </DeskSettingsSection>

          <DeskSettingsSection section-id="settings-schedule" index="06 / SCHEDULER" title="轮询与保活" description="设置后台查询间隔、每日保活和前台访问限流。">
            <fieldset class="nested-fields">
              <legend>私有号码轮询（每个号码独立计时）</legend>
              <div class="form-grid">
                <div class="settings-field"><span>最短间隔</span><AppNumber v-model="f.sms_poll_min" :min="5" :max="600" suffix="秒" ariaLabel="私有号码最短轮询间隔（秒）" /></div>
                <div class="settings-field"><span>最长间隔</span><AppNumber v-model="f.sms_poll_max" :min="5" :max="900" suffix="秒" ariaLabel="私有号码最长轮询间隔（秒）" /></div>
              </div>
              <p class="faint hint">已启用的私有号码各自独立排期，每次随机 25–45 秒，不再区分峰谷时段；公开号码不进入队列。</p>
            </fieldset>
            <fieldset class="nested-fields">
              <legend>公开号码按需刷新</legend>
              <div class="form-grid">
                <div class="settings-field"><span>最小查询间隔</span><AppNumber v-model="f.public_refresh_interval" :min="30" :max="3600" suffix="秒" ariaLabel="公开号码最小查询间隔（秒）" /></div>
                <div class="settings-field"><span>订单轮询</span><AppNumber v-model="f.order_poll_interval" :min="10" :max="600" suffix="秒" ariaLabel="订单轮询间隔（秒）" /></div>
              </div>
              <p class="faint hint">访客请求只读缓存；距上次尝试超过该间隔且无在途查询时，后台线程才拉取一次并替换缓存，前台不会等待上游。最低 30 秒。</p>
            </fieldset>
            <div class="form-grid">
              <div class="settings-field"><span>前台限流</span><AppNumber v-model="f.public_rate_limit" :min="1" :max="60" suffix="次/分" ariaLabel="前台限流（次/分）" /></div>
            </div>
            <div class="switch-field"><span>启用每日保活</span><AppSwitch v-model="f.keepalive_enabled" ariaLabel="启用每日保活" /></div>
            <fieldset class="nested-fields">
              <legend>保活窗口 · UTC</legend>
              <div class="form-grid">
                <div class="settings-field"><span>开始时间</span><AppInput v-model="f.keepalive_window_start" mono placeholder="02:00" ariaLabel="保活开始时间（UTC）" /></div>
                <div class="settings-field"><span>结束时间</span><AppInput v-model="f.keepalive_window_end" mono placeholder="06:00" ariaLabel="保活结束时间（UTC）" /></div>
              </div>
              <p class="faint hint">按 24 小时制填写，例如 02:00 至 06:00。</p>
            </fieldset>
          </DeskSettingsSection>

          <DeskSettingsSection section-id="settings-upstream" index="07 / UPSTREAM" title="上游参数" description="现有的套餐、默认支付方式与请求限制。">
            <div class="form-grid">
              <div class="settings-field"><span>$1 试用套餐 ID</span><AppInput v-model="f.kitesim_trial_package_id" mono placeholder="1958014808238002177" ariaLabel="试用套餐 ID" /></div>
              <div class="settings-field"><span>备用套餐 ID</span><AppInput v-model="f.kitesim_fallback_package_id" mono placeholder="1958014854161436673" ariaLabel="备用套餐 ID" /></div>
              <div class="settings-field form-wide"><span>默认支付方式</span><AppSelect v-model="f.kitesim_pay_method_id" :options="payMethodOptions" ariaLabel="默认支付方式" /></div>
              <div class="settings-field"><span>最小请求间隔</span><AppNumber v-model="f.kitesim_min_interval_ms" :min="0" :max="5000" suffix="ms" ariaLabel="最小请求间隔（毫秒）" /></div>
              <div class="settings-field"><span>最大并发</span><AppNumber v-model="f.kitesim_max_concurrency" :min="1" :max="8" ariaLabel="最大并发" /></div>
            </div>
          </DeskSettingsSection>

          <DeskSettingsSection section-id="settings-mcp" index="08 / AGENT ACCESS" title="MCP 与接口" description="允许站点用户创建 API Key，让 Agent 通过 MCP 读取自己名下的号码和验证码。">
            <div class="switch-field tg-switch">
              <div><strong>启用 MCP 接入</strong><p class="faint hint">关闭后 <code class="mono">/api/mcp</code> 立即拒绝所有请求，用户 Key 保留但不可用。</p></div>
              <AppSwitch v-model="f.mcp_enabled" ariaLabel="启用 MCP 接入" />
            </div>
            <div class="form-grid">
              <div class="settings-field"><span>每个 Key 每分钟刷新</span><AppNumber v-model="f.mcp_refresh_limit" :min="1" :max="60" suffix="次" ariaLabel="MCP 每分钟刷新次数" /></div>
              <div class="settings-field"><span>同一号码刷新间隔</span><AppNumber v-model="f.mcp_refresh_interval" :min="3" :max="120" suffix="秒" ariaLabel="同号刷新间隔（秒）" /></div>
              <div class="settings-field"><span>每个用户 Key 上限</span><AppNumber v-model="f.site_api_key_limit" :min="1" :max="50" suffix="个" ariaLabel="每个用户 API Key 上限" /></div>
            </div>
            <p class="faint hint">即时刷新会直接请求上游一次，并让该号码的后台轮询从当前时刻重新计时；仍共享上游节流。</p>
            <div class="switch-field">
              <div><strong>每日真实续费提醒</strong><p class="faint hint">每天 09:10（上海时间）汇总用户使用期已超过上游服务期的号码；用户续期时也会即时提醒。</p></div>
              <AppSwitch v-model="f.renewal_reminder_enabled" ariaLabel="发送每日真实续费提醒" />
            </div>
          </DeskSettingsSection>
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

    <div class="settings-sheet">
      <DeskSettingsSection section-id="settings-password" index="09 / SECURITY" title="管理员密码" description="单独提交密码修改，不会保存上方未提交的设置。">
        <form class="password-form" @submit.prevent="changePassword">
          <div class="form-grid">
            <div class="settings-field"><span>原密码</span><AppInput v-model="pwd.old" type="password" autocomplete="current-password" ariaLabel="原密码" :disabled="changingPwd" /></div>
            <div class="settings-field"><span>新密码</span><AppInput v-model="pwd.next" type="password" autocomplete="new-password" ariaLabel="新密码" :disabled="changingPwd" /></div>
          </div>
          <div class="inline-actions"><AppButton type="submit" variant="outline" :loading="changingPwd">修改密码</AppButton></div>
          <p v-if="passwordResult" class="notice" :class="passwordTone" :role="passwordTone === 'bad' ? 'alert' : 'status'">{{ passwordResult }}</p>
        </form>
      </DeskSettingsSection>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { useMessage } from 'naive-ui'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import AppNumber from '@/components/AppNumber.vue'
import AppSelect from '@/components/AppSelect.vue'
import AppSwitch from '@/components/AppSwitch.vue'
import Icon from '@/components/Icon.vue'
import DeskSettingsSection from '@/components/admin/DeskSettingsSection.vue'
import DeskState from '@/components/admin/DeskState.vue'
import { apiGet, apiPost, apiPut, ApiError } from '@/api/client'

interface SettingsForm {
  tg_enabled: boolean
  tg_bot_token: string
  tg_bot_username: string
  tg_chat_id: string
  tg_daily_report: boolean
  /** Form text only; buildValues serializes this as number[]. */
  tg_sms_number_ids: string
  nodeloc_oauth_enabled: boolean
  nodeloc_oauth_issuer: string
  nodeloc_oauth_client_id: string
  nodeloc_oauth_client_secret: string
  nodeloc_oauth_scopes: string
  nodeloc_oauth_redirect_uri: string
  site_register_daily_limit: number
  site_register_hourly_limit: number
  mail_provider: string
  mail_base: string
  mail_admin_password: string
  mail_domain: string
  sms_poll_min: number
  sms_poll_max: number
  public_refresh_interval: number
  cf_turnstile_enabled: boolean
  cf_turnstile_site_key: string
  cf_turnstile_secret: string
  public_base_url: string
  order_poll_interval: number
  public_rate_limit: number
  keepalive_enabled: boolean
  keepalive_window_start: string
  keepalive_window_end: string
  kitesim_trial_package_id: string
  kitesim_fallback_package_id: string
  kitesim_pay_method_id: string
  kitesim_min_interval_ms: number
  kitesim_max_concurrency: number
  mcp_enabled: boolean
  mcp_refresh_limit: number
  mcp_refresh_interval: number
  site_api_key_limit: number
  renewal_reminder_enabled: boolean
}

function emptySettings(): SettingsForm {
  return {
    tg_enabled: false,
    tg_bot_token: '',
    tg_bot_username: '',
    tg_chat_id: '',
    tg_daily_report: false,
    tg_sms_number_ids: '',
    nodeloc_oauth_enabled: false,
    nodeloc_oauth_issuer: 'https://www.nodeloc.com',
    nodeloc_oauth_client_id: '',
    nodeloc_oauth_client_secret: '',
    nodeloc_oauth_scopes: 'openid profile email',
    nodeloc_oauth_redirect_uri: '',
    site_register_daily_limit: 0,
    site_register_hourly_limit: 0,
    mail_provider: 'cf_admin_api',
    mail_base: '',
    mail_admin_password: '',
    mail_domain: '',
    sms_poll_min: 25,
    sms_poll_max: 45,
    public_refresh_interval: 40,
    cf_turnstile_enabled: false,
    cf_turnstile_site_key: '',
    cf_turnstile_secret: '',
    public_base_url: '',
    order_poll_interval: 10,
    public_rate_limit: 6,
    keepalive_enabled: true,
    keepalive_window_start: '02:00',
    keepalive_window_end: '06:00',
    kitesim_trial_package_id: '1958014808238002177',
    kitesim_fallback_package_id: '1958014854161436673',
    kitesim_pay_method_id: '2',
    kitesim_min_interval_ms: 300,
    kitesim_max_concurrency: 2,
    mcp_enabled: true,
    mcp_refresh_limit: 6,
    mcp_refresh_interval: 10,
    site_api_key_limit: 10,
    renewal_reminder_enabled: true,
  }
}

const message = useMessage()

const loading = ref(true)
const loadError = ref('')
const saving = ref(false)
const saveError = ref('')
const testing = ref(false)
const testResult = ref('')
const testTone = ref<'ok' | 'bad'>('ok')
const changingPwd = ref(false)
const passwordResult = ref('')
const passwordTone = ref<'ok' | 'bad'>('ok')
const f = ref<SettingsForm>(emptySettings())
const baseline = ref<SettingsForm>(emptySettings())
const snapshot = ref('')
const secretsSet = ref({ mail_admin_password: false, nodeloc_oauth_client_secret: false, cf_turnstile_secret: false })
const savedBotTokenMask = ref('')
const pwd = ref({ old: '', next: '' })
const serverCallback = ref('')
const callbackInsecure = computed(() => {
  const value = serverCallback.value
  return /^http:\/\//i.test(value) && !/^http:\/\/(localhost|127\.0\.0\.1|\[::1\])/i.test(value)
})
const oauthCallback = computed(() => {
  const base = f.value.public_base_url.trim()
  if (base) return `${base.replace(/\/$/, '')}/api/site/oauth/nodeloc/callback`
  if (f.value.nodeloc_oauth_redirect_uri) return f.value.nodeloc_oauth_redirect_uri
  return typeof window === 'undefined'
    ? '/api/site/oauth/nodeloc/callback'
    : `${window.location.origin}/api/site/oauth/nodeloc/callback`
})

function parseSmsNumberIds(text: string): number[] | null {
  const ids = new Set<number>()
  for (const part of text.split(/[\s,，、]+/).filter(Boolean)) {
    if (!/^#?[1-9]\d*$/.test(part)) return null
    const value = Number(part.replace(/^#/, ''))
    if (!Number.isSafeInteger(value)) return null
    ids.add(value)
    if (ids.size > 200) return null
  }
  return [...ids].sort((a, b) => a - b)
}
function savedNumberIds(value: unknown): string {
  if (!Array.isArray(value)) return ''
  return value.filter(id => typeof id === 'number' && Number.isSafeInteger(id) && id > 0)
    .map(id => `#${id}`).join(', ')
}
function tokenMask(value: unknown): string {
  if (typeof value !== 'string' || !value) return ''
  return /^(?:\*+|[A-Za-z0-9:_-]{4}\*{6}[A-Za-z0-9_-]{4})$/.test(value) ? value : '••••••••'
}
const botUsernamePattern = /^[A-Za-z][A-Za-z0-9_]{4,31}$/
function validAdminChat(value: string) {
  return value.startsWith('@') ? botUsernamePattern.test(value.slice(1))
    : /^-?[1-9]\d{0,15}$/.test(value) && Math.abs(Number(value)) < 2 ** 52
}
const telegramBotLink = computed(() => {
  const name = f.value.tg_bot_username.trim()
  return botUsernamePattern.test(name) ? `https://t.me/${name}` : ''
})
const smsNumberIds = computed(() => parseSmsNumberIds(f.value.tg_sms_number_ids))
const canTestTelegram = computed(() => baseline.value.tg_enabled && !!savedBotTokenMask.value && validAdminChat(baseline.value.tg_chat_id.trim()))

const providerOptions = [
  { label: 'cf_admin_api（推荐）', value: 'cf_admin_api' },
  { label: 'static_pool（预置邮箱池）', value: 'static_pool' },
]

const payMethodOptions = [
  { label: '2 · 支付宝（allinpay）', value: '2' },
  { label: '9 · 香港支付宝（mbpay）', value: '9' },
  { label: '22 · OnlyPay 收银台', value: '22' },
]

function str(data: Record<string, unknown>, key: string, fallback: string): string {
  const v = data[key]
  if (typeof v === 'string') return v
  if (typeof v === 'number') return String(v)
  return fallback
}

function num(data: Record<string, unknown>, key: string, fallback: number): number {
  const v = data[key]
  if (typeof v === 'number' && Number.isFinite(v)) return v
  if (typeof v === 'string' && v.trim() !== '' && Number.isFinite(Number(v))) return Number(v)
  return fallback
}

function bool(data: Record<string, unknown>, key: string, fallback: boolean): boolean {
  const v = data[key]
  if (typeof v === 'boolean') return v
  if (typeof v === 'number') return v !== 0
  if (typeof v === 'string') return v === 'true' || v === '1'
  return fallback
}

function buildValues(): Record<string, unknown> {
  const v: Record<string, unknown> = {
    tg_enabled: f.value.tg_enabled,
    tg_bot_username: f.value.tg_bot_username.trim(),
    tg_chat_id: f.value.tg_chat_id.trim(),
    tg_daily_report: f.value.tg_daily_report,
    tg_sms_number_ids: smsNumberIds.value,
    nodeloc_oauth_enabled: f.value.nodeloc_oauth_enabled,
    nodeloc_oauth_issuer: f.value.nodeloc_oauth_issuer.trim(),
    nodeloc_oauth_client_id: f.value.nodeloc_oauth_client_id.trim(),
    nodeloc_oauth_scopes: f.value.nodeloc_oauth_scopes.trim(),
    nodeloc_oauth_redirect_uri: f.value.nodeloc_oauth_redirect_uri.trim(),
    site_register_daily_limit: Math.max(0, Math.min(100000, Number(f.value.site_register_daily_limit) || 0)),
    site_register_hourly_limit: Math.max(0, Math.min(100000, Number(f.value.site_register_hourly_limit) || 0)),
    mail_provider: f.value.mail_provider,
    mail_base: f.value.mail_base,
    mail_domain: f.value.mail_domain,
    sms_poll_min: f.value.sms_poll_min,
    sms_poll_max: f.value.sms_poll_max,
    public_refresh_interval: Math.max(30, Number(f.value.public_refresh_interval) || 40),
    cf_turnstile_enabled: f.value.cf_turnstile_enabled,
    cf_turnstile_site_key: f.value.cf_turnstile_site_key.trim(),
    ...(f.value.cf_turnstile_secret.trim() ? { cf_turnstile_secret: f.value.cf_turnstile_secret.trim() } : {}),
    public_base_url: f.value.public_base_url.trim(),
    order_poll_interval: f.value.order_poll_interval,
    public_rate_limit: f.value.public_rate_limit,
    keepalive_enabled: f.value.keepalive_enabled,
    keepalive_window_start: f.value.keepalive_window_start,
    keepalive_window_end: f.value.keepalive_window_end,
    kitesim_trial_package_id: f.value.kitesim_trial_package_id,
    kitesim_fallback_package_id: f.value.kitesim_fallback_package_id,
    kitesim_pay_method_id: Number(f.value.kitesim_pay_method_id) || 2,
    kitesim_min_interval_ms: f.value.kitesim_min_interval_ms,
    kitesim_max_concurrency: f.value.kitesim_max_concurrency,
    mcp_enabled: f.value.mcp_enabled,
    mcp_refresh_limit: Math.max(1, Math.min(60, Number(f.value.mcp_refresh_limit) || 6)),
    mcp_refresh_interval: Math.max(3, Math.min(120, Number(f.value.mcp_refresh_interval) || 10)),
    site_api_key_limit: Math.max(1, Math.min(50, Number(f.value.site_api_key_limit) || 10)),
    renewal_reminder_enabled: f.value.renewal_reminder_enabled,
  }
  const token = f.value.tg_bot_token.trim()
  if (token && !token.includes('*')) v.tg_bot_token = token
  const mailPwd = f.value.mail_admin_password.trim()
  if (mailPwd && !mailPwd.includes('*')) v.mail_admin_password = mailPwd
  const oauthSecret = f.value.nodeloc_oauth_client_secret.trim()
  if (oauthSecret && !oauthSecret.includes('*')) v.nodeloc_oauth_client_secret = oauthSecret
  return v
}

const hasUnusableSecret = computed(() => [f.value.tg_bot_token, f.value.mail_admin_password, f.value.nodeloc_oauth_client_secret].some((value) => value.includes('*')))
const dirty = computed(() => snapshot.value !== '' && (hasUnusableSecret.value || JSON.stringify(buildValues()) !== snapshot.value))

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    try {
      const status = await apiGet<{ callback_url?: string }>('/site/oauth/nodeloc/status')
      serverCallback.value = status.callback_url || ''
    } catch { serverCallback.value = '' }
    const data = await apiGet<Record<string, unknown>>('/admin/settings')
    const next = emptySettings()

    next.tg_enabled = bool(data, 'tg_enabled', false)
    savedBotTokenMask.value = tokenMask(data.tg_bot_token)
    next.tg_bot_username = str(data, 'tg_bot_username', '')
    next.tg_chat_id = str(data, 'tg_chat_id', '')
    next.tg_daily_report = bool(data, 'tg_daily_report', false)
    next.tg_sms_number_ids = savedNumberIds(data.tg_sms_number_ids)

    next.nodeloc_oauth_enabled = bool(data, 'nodeloc_oauth_enabled', false)
    next.nodeloc_oauth_issuer = str(data, 'nodeloc_oauth_issuer', 'https://www.nodeloc.com')
    next.nodeloc_oauth_client_id = str(data, 'nodeloc_oauth_client_id', '')
    secretsSet.value.nodeloc_oauth_client_secret = str(data, 'nodeloc_oauth_client_secret', '') !== ''
    next.nodeloc_oauth_scopes = str(data, 'nodeloc_oauth_scopes', 'openid profile email')
    next.nodeloc_oauth_redirect_uri = str(data, 'nodeloc_oauth_redirect_uri', '')
    next.site_register_daily_limit = num(data, 'site_register_daily_limit', 0)
    next.site_register_hourly_limit = num(data, 'site_register_hourly_limit', 0)

    next.mail_provider = str(data, 'mail_provider', 'cf_admin_api')
    next.mail_base = str(data, 'mail_base', '')
    secretsSet.value.mail_admin_password = str(data, 'mail_admin_password', '') !== ''
    next.mail_domain = str(data, 'mail_domain', '')

    next.sms_poll_min = num(data, 'sms_poll_min', 25)
    next.sms_poll_max = num(data, 'sms_poll_max', 45)
    next.public_refresh_interval = num(data, 'public_refresh_interval', 40)
    next.cf_turnstile_enabled = bool(data, 'cf_turnstile_enabled', false)
    next.cf_turnstile_site_key = str(data, 'cf_turnstile_site_key', '')
    secretsSet.value.cf_turnstile_secret = str(data, 'cf_turnstile_secret', '') !== ''
    next.cf_turnstile_secret = ''
    next.public_base_url = str(data, 'public_base_url', '')
    next.order_poll_interval = num(data, 'order_poll_interval', 10)
    next.public_rate_limit = num(data, 'public_rate_limit', 6)
    next.keepalive_enabled = bool(data, 'keepalive_enabled', true)
    next.keepalive_window_start = str(data, 'keepalive_window_start', '02:00')
    next.keepalive_window_end = str(data, 'keepalive_window_end', '06:00')

    next.kitesim_trial_package_id = str(data, 'kitesim_trial_package_id', '')
    next.kitesim_fallback_package_id = str(data, 'kitesim_fallback_package_id', '')
    next.kitesim_pay_method_id = String(num(data, 'kitesim_pay_method_id', 2))
    next.kitesim_min_interval_ms = num(data, 'kitesim_min_interval_ms', 300)
    next.kitesim_max_concurrency = num(data, 'kitesim_max_concurrency', 2)

    next.mcp_enabled = bool(data, 'mcp_enabled', true)
    next.mcp_refresh_limit = num(data, 'mcp_refresh_limit', 6)
    next.mcp_refresh_interval = num(data, 'mcp_refresh_interval', 10)
    next.site_api_key_limit = num(data, 'site_api_key_limit', 10)
    next.renewal_reminder_enabled = bool(data, 'renewal_reminder_enabled', true)

    f.value = { ...next }
    baseline.value = { ...next }
    snapshot.value = JSON.stringify(buildValues())
  } catch (err) {
    loadError.value = err instanceof ApiError ? err.message : '加载设置失败'
  } finally {
    loading.value = false
  }
}

function reset() {
  f.value = { ...baseline.value }
  saveError.value = ''
}

async function save() {
  if (loading.value || loadError.value || saving.value || testing.value || !dirty.value) return
  if (hasUnusableSecret.value) {
    saveError.value = '凭据不能包含星号。若不需修改，请留空。'
    return
  }
  const name = f.value.tg_bot_username.trim()
  const chat = f.value.tg_chat_id.trim()
  const ids = smsNumberIds.value
  const oauthIssuer = f.value.nodeloc_oauth_issuer.trim()
  const oauthClientId = f.value.nodeloc_oauth_client_id.trim()
  const oauthSecret = f.value.nodeloc_oauth_client_secret.trim()
  const oauthRedirect = f.value.nodeloc_oauth_redirect_uri.trim()
  const oauthScopes = f.value.nodeloc_oauth_scopes.trim().split(/\s+/).filter(Boolean)
  const oauthEnabled = f.value.nodeloc_oauth_enabled
  if (f.value.sms_poll_max < f.value.sms_poll_min) {
    saveError.value = '私有号码最长间隔不能小于最短间隔。'
    return
  }
  if (f.value.cf_turnstile_enabled && (!f.value.cf_turnstile_site_key.trim()
      || (!f.value.cf_turnstile_secret.trim() && !secretsSet.value.cf_turnstile_secret))) {
    saveError.value = '启用 Cloudflare 旋转门前请填写 Site Key 和 Secret Key。'
    return
  }
  const publicBase = f.value.public_base_url.trim()
  if (publicBase && !/^https?:\/\/[^/]+$/i.test(publicBase)) {
    saveError.value = '站点公开地址应为 http(s)://域名[:端口]，不要带路径。'
    return
  }
  try {
    if (oauthIssuer && (new URL(oauthIssuer).protocol !== 'https:' || new URL(oauthIssuer).pathname !== '/')) throw new Error('issuer')
    if (oauthRedirect && !/^https?:\/\//.test(oauthRedirect)) throw new Error('redirect')
  } catch {
    saveError.value = 'NodeLoc Issuer 必须是 HTTPS 站点根地址，回调地址必须是完整的 HTTP(S) 地址。'
    return
  }
  // 未启用 NodeLoc 登录时允许这些字段为空，否则关闭状态下的其它设置无法保存。
  if (oauthEnabled || oauthScopes.length) {
    if (!oauthScopes.includes('openid') || oauthScopes.some(scope => !['openid', 'profile', 'email', 'nodeloc.tier'].includes(scope))) {
      saveError.value = 'NodeLoc Scopes 必须包含 openid，且只能使用 openid、profile、email、nodeloc.tier。'
      return
    }
  }
  if (oauthEnabled && (!oauthIssuer || !oauthClientId || (!oauthSecret && !secretsSet.value.nodeloc_oauth_client_secret))) {
    saveError.value = '启用 NodeLoc 登录前请填写 Issuer、Client ID 和 Client Secret。'
    return
  }
  if (name && !botUsernamePattern.test(name)) {
    saveError.value = '机器人用户名须以英文字母开头，共 5–32 位，只包含字母、数字和下划线，不加 @。'
    return
  }
  if (chat && !validAdminChat(chat)) {
    saveError.value = '管理员接收 Chat ID 应为数字会话 ID 或以 @ 开头的频道名。'
    return
  }
  if (ids === null) {
    saveError.value = '请更正「推送给管理员的私人号码 #ID」。'
    return
  }
  saving.value = true
  saveError.value = ''
  const values = buildValues()
  try {
    const data = await apiPut<Record<string, unknown>>('/admin/settings', { values })
    if (data && 'tg_bot_token' in data) savedBotTokenMask.value = tokenMask(data.tg_bot_token)
    else if (values.tg_bot_token) savedBotTokenMask.value = '••••••••'
    if (values.mail_admin_password) secretsSet.value.mail_admin_password = true
    if (values.cf_turnstile_secret) secretsSet.value.cf_turnstile_secret = true
    if (values.nodeloc_oauth_client_secret) secretsSet.value.nodeloc_oauth_client_secret = true
    f.value = { ...f.value, tg_bot_token: '', tg_bot_username: name, tg_chat_id: chat, tg_sms_number_ids: savedNumberIds(ids), mail_admin_password: '', nodeloc_oauth_client_secret: '' }
    baseline.value = { ...f.value }
    snapshot.value = JSON.stringify(buildValues())
    testResult.value = ''
    message.success('设置已保存')
  } catch (err) {
    const reason = err instanceof ApiError && err.status >= 400 && err.status < 500 ? err.message : '保存设置失败'
    const token = f.value.tg_bot_token.trim()
    saveError.value = token ? reason.split(token).join('••••••••') : reason
  } finally {
    saving.value = false
  }
}

async function testTg() {
  if (testing.value || saving.value || loadError.value || !canTestTelegram.value) return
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

async function changePassword() {
  if (changingPwd.value) return
  if (!pwd.value.old || !pwd.value.next) {
    passwordTone.value = 'bad'
    passwordResult.value = '请填写原密码和新密码。'
    return
  }
  changingPwd.value = true
  passwordResult.value = ''
  try {
    await apiPost('/admin/password', {
      old_password: pwd.value.old,
      new_password: pwd.value.next,
    })
    pwd.value = { old: '', next: '' }
    passwordTone.value = 'ok'
    passwordResult.value = '密码已修改，下次登录时请使用新密码。'
  } catch (err) {
    passwordTone.value = 'bad'
    passwordResult.value = err instanceof ApiError ? err.message : '修改密码失败'
  } finally {
    changingPwd.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.settings-desk { display: grid; gap: 18px; min-width: 0; container-type: inline-size; }
.settings-sheet { border: 1px solid var(--line); border-radius: var(--r-lg, 12px); background: var(--surface); min-width: 0; }
.settings-index {
  position: sticky; top: 0; z-index: 6; display: flex; flex-wrap: wrap; align-items: center;
  gap: 2px 6px; padding: 4px 6px; border: 1px solid var(--line); border-radius: var(--r-lg);
  background: color-mix(in srgb, var(--bg) 92%, transparent); backdrop-filter: blur(8px);
}
.settings-index a {
  display: inline-flex; align-items: center; min-height: 40px; padding: 0 9px;
  color: var(--acc); border-radius: var(--r-sm); font-size: var(--fs-13, 13px); font-weight: 600;
}
.settings-index a:hover { background: var(--acc-soft); text-decoration: none; }
.config-fields, .nested-fields { min-inline-size: 0; padding: 0; margin: 0; border: 0; }
.config-fields > section + section { border-top: 1px solid var(--line); }
.nested-fields {
  padding: 11px 12px; border: 1px solid var(--line); border-radius: var(--r-md);
  background: var(--muted-surface);
}
.nested-fields legend { font-weight: 600; padding: 0 6px; margin-bottom: 7px; color: var(--ink-2); font-size: var(--fs-13, 13px); }
.form-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 11px 14px; }
.form-wide { grid-column: 1 / -1; }
.settings-field { display: grid; gap: 5px; min-width: 0; }
.settings-field > span { font-weight: 600; color: var(--ink-2); font-size: var(--fs-13, 13px); }
.switch-field { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 5px 8px; border-bottom: 1px solid var(--line); min-height: var(--touch); padding-block: 5px; }
.hint { font-size: var(--fs-13, 13px); overflow-wrap: anywhere; }
.tg-switch { min-height: 44px; }
.tg-switch > div { flex: 1 1 18ch; min-width: 0; }
.tg-reference { justify-self: start; padding-inline-start: 0; color: var(--acc); }
.tg-id-input {
  width: 100%; min-width: 0; min-height: 60px; padding: 8px 11px; resize: vertical;
  border: 1px solid var(--control-line); border-radius: var(--r-sm); color: var(--ink-1); background: var(--surface);
  font-size: var(--fs-13);
}
.tg-id-input:focus-visible { outline: 0; border-color: var(--acc); box-shadow: var(--sh-focus); }
.tg-id-input[aria-invalid='true'] { border-color: var(--bad); }
.tg-invalid { color: var(--bad); }
.oauth-app-link { display: inline-flex; align-items: center; min-height: 40px; gap: 4px; color: var(--acc); text-decoration: underline; text-underline-offset: 3px; }
.oauth-callback { overflow-wrap: anywhere; }
.oauth-warning { color: var(--warn); }
@container (max-width: 460px) { .tg-grid { grid-template-columns: minmax(0, 1fr); } }
.nested-fields .hint { margin-top: 6px; }
.password-form { display: grid; gap: 12px; }
.inline-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 7px 10px; }
.inline-actions .hint { flex: 1 1 24ch; }
.save-bar {
  display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap;
  gap: 8px 14px; padding: 12px clamp(14px, 3vw, 26px); border-top: 1px solid var(--line);
}
.save-state { font-size: var(--fs-13, 13px); }
.save-state.dirty { color: var(--warn); font-weight: 600; }
.save-error { flex: 1 0 100%; }
.notice { overflow-wrap: anywhere; }
@container (max-width: 380px) {
  .form-grid { grid-template-columns: minmax(0, 1fr); }
  .save-bar .inline-actions { flex: 1 0 100%; }
}
@media (pointer: coarse) {
  .settings-desk .btn, .settings-index a { min-height: 44px; }
}
</style>

<template>
  <div class="wrap">
    <div class="panel card">
      <header class="head">
        <BrandMark sub="初始化向导" />
        <p class="lede">
          第一次使用，先把管理员账号和邮箱接口配好。之后所有配置都能在后台「设置」里随时修改，不用重启。
        </p>
      </header>

      <ol class="steps" aria-label="初始化步骤">
        <li
          v-for="(s, i) in steps"
          :key="s"
          :class="{ done: step > i + 1, current: step === i + 1 }"
        >
          <span class="dot">
            <Icon v-if="step > i + 1" name="check" :size="12" />
            <span v-else class="mono">{{ i + 1 }}</span>
          </span>
          <span class="lbl">{{ s }}</span>
        </li>
      </ol>

      <form v-if="step === 1" class="form" @submit.prevent="next">
        <div class="field">
          <span class="field-label">管理员用户名</span>
          <AppInput v-model="form.username" placeholder="admin" aria-label="管理员用户名" />
        </div>
        <div class="field">
          <span class="field-label">管理员密码</span>
          <AppInput
            v-model="form.password"
            type="password"
            placeholder="至少 8 位"
            aria-label="管理员密码"
          />
          <span class="field-hint">至少 8 个字符，建议混合大小写与数字。</span>
        </div>
        <div class="field">
          <span class="field-label">确认密码</span>
          <AppInput
            v-model="form.password2"
            type="password"
            placeholder="再输一次"
            aria-label="确认密码"
            @enter="next"
          />
        </div>

        <div v-if="error" class="notice bad" role="alert">
          <Icon name="alert" :size="15" />
          <span>{{ error }}</span>
        </div>

        <AppButton type="submit" variant="primary" size="lg" block>下一步</AppButton>
      </form>

      <form v-else-if="step === 2" class="form" @submit.prevent="submit">
        <div class="notice info">
          <Icon name="info" :size="15" />
          <span>
            用于「一键注册账号」时自动建邮箱、收验证码。填写 temp-mail 部署的管理员密码即可（公开建箱接口需要人机验证，管理员接口不需要）。可以留空，之后再补。
          </span>
        </div>

        <div class="field">
          <span class="field-label">temp-mail 接口地址</span>
          <AppInput
            v-model="form.mail_base"
            mono
            placeholder="https://temp-mail.api.kaoqy.me"
            aria-label="temp-mail 接口地址"
          />
        </div>
        <div class="field">
          <span class="field-label">temp-mail 管理员密码</span>
          <AppInput
            v-model="form.mail_admin_password"
            type="password"
            placeholder="ADMIN_PASSWORD（可留空）"
            aria-label="temp-mail 管理员密码"
          />
        </div>
        <div class="field">
          <span class="field-label">邮箱域名</span>
          <AppInput
            v-model="form.mail_domain"
            mono
            placeholder="kaoqy.me（可留空）"
            aria-label="邮箱域名"
            @enter="submit"
          />
        </div>

        <div v-if="error" class="notice bad" role="alert">
          <Icon name="alert" :size="15" />
          <span>{{ error }}</span>
        </div>

        <div class="form-row">
          <AppButton variant="outline" @click="step = 1">上一步</AppButton>
          <AppButton type="submit" variant="primary" size="lg" block :loading="submitting">
            完成初始化
          </AppButton>
        </div>
      </form>

      <div v-else class="done">
        <div class="done-mark" aria-hidden="true">
          <Icon name="check" :size="26" />
        </div>
        <h2>初始化完成</h2>
        <p>正在进入后台…</p>
        <RouterLink to="/admin" class="btn btn-outline btn-sm">手动进入</RouterLink>
      </div>

      <footer class="foot">
        <span class="faint">所有配置（Telegram / 轮询 / 套餐 / 保活）都能在后台「设置」里修改。</span>
        <span v-if="version" class="chip mono">v{{ version }}</span>
      </footer>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import BrandMark from '@/components/BrandMark.vue'
import Icon from '@/components/Icon.vue'
import { apiGet, apiPost, ApiError } from '@/api/client'
import type { SetupStatus } from '@/api/types'
import { markAuthed, resetSetupCache } from '@/router'

const router = useRouter()

const steps = ['管理员', '邮箱接口', '完成'] as const
const step = ref(1)
const submitting = ref(false)
const error = ref('')
const version = ref('')

const form = ref({
  username: 'admin',
  password: '',
  password2: '',
  mail_base: 'https://temp-mail.api.kaoqy.me',
  mail_admin_password: '',
  mail_domain: 'kaoqy.me',
})

function next() {
  error.value = ''
  if (!form.value.username.trim()) {
    error.value = '请填写管理员用户名'
    return
  }
  if (form.value.password.length < 8) {
    error.value = '密码至少 8 位'
    return
  }
  if (form.value.password !== form.value.password2) {
    error.value = '两次输入的密码不一致'
    return
  }
  step.value = 2
}

async function submit() {
  if (submitting.value) return
  error.value = ''
  submitting.value = true
  try {
    await apiPost('/public/setup', {
      username: form.value.username.trim(),
      password: form.value.password,
      mail_base: form.value.mail_base.trim(),
      mail_admin_password: form.value.mail_admin_password,
      mail_domain: form.value.mail_domain.trim(),
    })
    step.value = 3
    markAuthed(true)
    resetSetupCache()
    window.setTimeout(() => {
      void router.replace('/admin')
    }, 900)
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : '初始化失败，请稍后重试'
  } finally {
    submitting.value = false
  }
}

onMounted(async () => {
  try {
    const data = await apiGet<SetupStatus>('/public/setup-status')
    version.value = data.version
  } catch {
    version.value = ''
  }
})
</script>

<style scoped>
.wrap {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px 16px;
}

.panel {
  width: 100%;
  max-width: 480px;
  padding: 26px 26px 20px;
  display: flex;
  flex-direction: column;
  gap: 20px;
  animation: fade-up 200ms cubic-bezier(0.2, 0.7, 0.3, 1) both;
}

.head {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.lede {
  font-size: 12.5px;
  line-height: 1.7;
  color: var(--text-faint);
}

/* steps */

.steps {
  display: flex;
  align-items: center;
  gap: 6px;
}

.steps li {
  display: flex;
  align-items: center;
  gap: 7px;
  flex: 1;
  min-width: 0;
  position: relative;
  color: var(--text-faint);
  font-size: 11.5px;
}

.steps li:not(:last-child)::after {
  content: '';
  flex: 1;
  height: 1px;
  background: var(--line);
  margin-right: 4px;
}

.steps li.done:not(:last-child)::after,
.steps li.current:not(:last-child)::after {
  background: linear-gradient(90deg, rgba(99, 102, 241, 0.6), var(--line));
}

.dot {
  width: 22px;
  height: 22px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: 50%;
  border: 1px solid var(--line-2);
  background: var(--panel-2);
  font-size: 10.5px;
  transition: background var(--t), color var(--t), border-color var(--t);
}

.steps li.current .dot {
  background: var(--grad);
  border-color: transparent;
  color: #fff;
}

.steps li.done .dot {
  background: var(--ok-soft);
  border-color: rgba(52, 211, 153, 0.4);
  color: var(--ok);
}

.steps li.current .lbl,
.steps li.done .lbl {
  color: var(--text-dim);
}

.lbl {
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* form */

.form {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.form-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.form-row .btn-block {
  flex: 1;
}

/* done */

.done {
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  gap: 8px;
  padding: 18px 0 10px;
}

.done-mark {
  width: 56px;
  height: 56px;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: var(--ok-soft);
  border: 1px solid rgba(52, 211, 153, 0.4);
  color: var(--ok);
  animation: pop 200ms cubic-bezier(0.2, 0.7, 0.3, 1) both;
}

.done h2 {
  font-size: 16px;
  font-weight: 700;
}

.done p {
  font-size: 12.5px;
  color: var(--text-faint);
}

.foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding-top: 14px;
  border-top: 1px solid var(--line);
  font-size: 11px;
  line-height: 1.6;
}

.foot .faint {
  max-width: 340px;
}

@media (max-width: 420px) {
  .panel {
    padding: 20px 18px 16px;
  }

  .steps li {
    font-size: 10.5px;
  }
}
</style>

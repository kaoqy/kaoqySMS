<template>
  <div class="login">
    <section class="aside" aria-hidden="true">
      <BrandMark sub="接码面板" />
      <div class="aside-body">
        <h1>把号码、短信、支付<br />收进同一个面板。</h1>
        <p>账号池自动注册、号码选购、支付跟踪、短信轮询 —— 一条链路跑完。</p>
        <ul class="feats">
          <li>
            <span class="fico"><Icon name="users" :size="16" /></span>
            <span class="ftxt"><strong>账号池</strong><span>批量注册、自动保活、状态可视</span></span>
          </li>
          <li>
            <span class="fico"><Icon name="wallet" :size="16" /></span>
            <span class="ftxt"><strong>选号下单</strong><span>套餐推荐、支付宝链接、支付倒计时</span></span>
          </li>
          <li>
            <span class="fico"><Icon name="message" :size="16" /></span>
            <span class="ftxt"><strong>短信面板</strong><span>实时抓取、验证码一键复制</span></span>
          </li>
        </ul>
      </div>
      <p class="aside-foot">自托管 · 数据留在你自己的服务器上</p>
    </section>

    <section class="main">
      <form class="card form" @submit.prevent="submit">
        <div class="form-head">
          <span class="badge">ADMIN</span>
          <h2>管理员登录</h2>
          <p>使用初始化时设置的管理员账号进入后台。</p>
        </div>

        <div class="field">
          <span class="field-label">用户名</span>
          <AppInput
            v-model="username"
            placeholder="admin"
            aria-label="用户名"
            autofocus
          />
        </div>
        <div class="field">
          <span class="field-label">密码</span>
          <AppInput
            v-model="password"
            type="password"
            placeholder="请输入密码"
            aria-label="密码"
            @enter="submit"
          />
        </div>

        <div v-if="error" class="notice bad" role="alert">
          <Icon name="alert" :size="15" />
          <span>{{ error }}</span>
        </div>

        <AppButton type="submit" variant="primary" size="lg" block :loading="loading">
          登录
        </AppButton>

        <div v-if="needsSetup" class="notice warn">
          <Icon name="info" :size="15" />
          <span>
            系统还没有初始化，先完成
            <a class="inline-link" href="/setup">初始化向导</a>
            创建管理员。
          </span>
        </div>

        <div class="form-foot">
          <a class="inline-link" href="/">← 返回号码墙</a>
        </div>
      </form>
    </section>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import BrandMark from '@/components/BrandMark.vue'
import Icon from '@/components/Icon.vue'
import { apiGet, ApiError } from '@/api/client'
import type { SetupStatus } from '@/api/types'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

const username = ref('admin')
const password = ref('')
const loading = ref(false)
const error = ref('')
const needsSetup = ref(false)

async function submit() {
  if (loading.value) return
  error.value = ''
  loading.value = true
  try {
    await auth.login(username.value.trim(), password.value)
    const next = typeof route.query.next === 'string' ? route.query.next : '/admin'
    await router.replace(next)
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : '登录失败，请稍后重试'
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  try {
    const data = await apiGet<SetupStatus>('/public/setup-status')
    needsSetup.value = data.needs_setup
  } catch {
    needsSetup.value = false
  }
})
</script>

<style scoped>
.login {
  min-height: 100vh;
  display: grid;
  grid-template-columns: 1fr;
}

/* ---------- brand side ---------- */

.aside {
  display: none;
}

@media (min-width: 960px) {
  .login {
    grid-template-columns: 1.05fr 1fr;
  }

  .aside {
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    gap: 32px;
    padding: 34px 40px;
    border-right: 1px solid var(--line);
    background:
      radial-gradient(120% 80% at 0% 0%, rgba(79, 70, 229, 0.16), transparent 55%),
      radial-gradient(100% 70% at 100% 100%, rgba(6, 182, 212, 0.12), transparent 60%);
  }
}

.aside-body {
  max-width: 440px;
}

.aside-body h1 {
  font-size: clamp(26px, 2.6vw, 34px);
  font-weight: 700;
  letter-spacing: -0.035em;
  line-height: 1.18;
  background: linear-gradient(120deg, var(--text) 40%, var(--brand) 100%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}

.aside-body > p {
  margin-top: 14px;
  font-size: 13px;
  line-height: 1.75;
  color: var(--text-dim);
  max-width: 380px;
}

.feats {
  display: flex;
  flex-direction: column;
  gap: 14px;
  margin-top: 30px;
}

.feats li {
  display: flex;
  align-items: flex-start;
  gap: 12px;
}

.fico {
  width: 32px;
  height: 32px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: 9px;
  background: var(--panel-2);
  border: 1px solid var(--line);
  color: var(--brand);
}

.ftxt {
  display: flex;
  flex-direction: column;
  gap: 1px;
  line-height: 1.5;
}

.ftxt strong {
  font-size: 12.5px;
  font-weight: 600;
}

.ftxt span {
  font-size: 11.5px;
  color: var(--text-faint);
}

.aside-foot {
  font-size: 11px;
  color: var(--text-faint);
  letter-spacing: 0.02em;
}

/* ---------- form side ---------- */

.main {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 32px 20px;
}

.form {
  width: 100%;
  max-width: 380px;
  padding: 26px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  animation: fade-up 200ms cubic-bezier(0.2, 0.7, 0.3, 1) both;
}

.form-head {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 2px;
}

.badge {
  align-self: flex-start;
  font-size: 9.5px;
  font-weight: 700;
  letter-spacing: 0.16em;
  color: var(--brand);
  padding: 3px 7px;
  border-radius: 5px;
  background: var(--brand-soft);
}

.form-head h2 {
  font-size: 20px;
  font-weight: 700;
  letter-spacing: -0.025em;
}

.form-head p {
  font-size: 12px;
  color: var(--text-faint);
}

.inline-link {
  color: var(--brand);
  text-decoration: underline;
  text-decoration-color: rgba(99, 102, 241, 0.4);
  text-underline-offset: 2px;
}

.inline-link:hover {
  text-decoration-color: var(--brand);
}

.form-foot {
  display: flex;
  justify-content: center;
  font-size: 11.5px;
  color: var(--text-faint);
  padding-top: 2px;
}
</style>

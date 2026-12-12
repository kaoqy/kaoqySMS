<template>
  <div class="login">
    <div class="corner">
      <ThemeSwitch variant="toggle" />
    </div>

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
          <span class="badge mono">ADMIN</span>
          <h2>管理员登录</h2>
          <p>使用初始化时设置的管理员账号进入后台。</p>
        </div>

        <div class="field">
          <span class="field-label">用户名</span>
          <AppInput v-model="username" placeholder="admin" aria-label="用户名" autofocus />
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
import ThemeSwitch from '@/components/ThemeSwitch.vue'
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

.corner {
  position: fixed;
  top: var(--sp-4);
  right: var(--sp-4);
  z-index: var(--z-header);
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
    gap: var(--sp-7);
    padding: var(--sp-7) var(--sp-8);
    border-right: 1px solid var(--line);
  }
}

.aside-body {
  max-width: 440px;
}

.aside-body h1 {
  font-size: clamp(26px, 2.6vw, 34px);
  font-weight: var(--fw-bold);
  letter-spacing: -0.035em;
  line-height: 1.18;
  color: var(--ink-1);
}

.aside-body > p {
  margin-top: var(--sp-3);
  font-size: var(--fs-13);
  line-height: var(--lh-loose);
  color: var(--ink-2);
  max-width: 380px;
}

.feats {
  display: flex;
  flex-direction: column;
  gap: var(--sp-3);
  margin-top: var(--sp-7);
}

.feats li {
  display: flex;
  align-items: flex-start;
  gap: var(--sp-3);
}

.fico {
  width: 30px;
  height: 30px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: var(--r-xs);
  background: var(--acc-soft);
  border: 1px solid var(--acc-line);
  color: var(--acc);
}

.ftxt {
  display: flex;
  flex-direction: column;
  gap: 1px;
  line-height: 1.5;
}

.ftxt strong {
  font-size: var(--fs-12);
  font-weight: var(--fw-semibold);
  color: var(--ink-1);
}

.ftxt span {
  font-size: var(--fs-11);
  color: var(--ink-3);
}

.aside-foot {
  font-size: var(--fs-11);
  color: var(--ink-3);
  letter-spacing: 0.02em;
}

/* ---------- form side ---------- */

.main {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--sp-7) var(--sp-5);
}

.form {
  width: 100%;
  max-width: 380px;
  padding: var(--sp-6);
  display: flex;
  flex-direction: column;
  gap: var(--sp-4);
  animation: fade-up var(--dur-3) var(--ease-out) both;
}

.form-head {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 2px;
}

.badge {
  align-self: flex-start;
  font-size: var(--fs-10);
  font-weight: var(--fw-bold);
  letter-spacing: 0.16em;
  color: var(--acc);
  padding: 3px 7px;
  border-radius: var(--r-xs);
  background: var(--acc-soft);
  border: 1px solid var(--acc-line);
}

.form-head h2 {
  font-size: var(--fs-18);
  font-weight: var(--fw-bold);
  letter-spacing: var(--ls-tight);
  color: var(--ink-1);
}

.form-head p {
  font-size: var(--fs-12);
  color: var(--ink-3);
}

.inline-link {
  color: var(--acc);
  text-decoration: underline;
  text-decoration-color: var(--acc-line);
  text-underline-offset: 2px;
}

.inline-link:hover {
  text-decoration-color: var(--acc);
}

.form-foot {
  display: flex;
  justify-content: center;
  font-size: var(--fs-11);
  color: var(--ink-3);
  padding-top: 2px;
}
</style>

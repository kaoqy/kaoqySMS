<template>
  <div class="guided">
    <ol class="guided-steps" aria-label="Dial 引导注册步骤">
      <li v-for="(entry, index) in DIAL_GUIDED_STEPS" :key="entry.key"
        :class="{ current: step === entry.key, done: stepIndex > index }"
        :aria-current="step === entry.key ? 'step' : undefined">
        <span class="mono">{{ index + 1 }}</span>{{ entry.label }}
      </li>
    </ol>

    <p v-if="notice" class="notice" :class="paused ? 'warn' : 'info'" role="status">
      <Icon :name="paused ? 'alert' : 'info'" :size="15" /><span>{{ notice }}</span>
    </p>
    <p v-if="error" class="notice bad" role="alert">{{ error }}</p>

    <form v-if="step !== 'done'" class="guided-form" @submit.prevent="submitCurrent">
      <template v-if="step === 'coupon'">
        <div class="form-field">
          <span>邮箱 *</span>
          <AppInput v-model="email" type="email" mono placeholder="name@example.com"
            ariaLabel="Dial 注册邮箱" autocomplete="email" :disabled="submitting" />
          <p class="faint form-hint">验证码将发送到该邮箱；邮箱全局唯一，pending 账号用同一邮箱可续跑。</p>
        </div>
        <div class="form-field">
          <span>Coupon（选填）</span>
          <AppInput v-model="coupon" type="password" placeholder="注册暂停时需要 coupon"
            ariaLabel="Dial 注册 coupon" autocomplete="off" :disabled="submitting" />
          <p class="faint form-hint">Dial 当前暂停新注册时需填写 coupon；没有 coupon 会保留为 pending，拿到后再继续。</p>
        </div>
      </template>

      <template v-else-if="step === 'verify_email'">
        <p class="faint form-hint">验证码已发送到 <strong class="mono">{{ email }}</strong>，请输入邮箱验证码。</p>
        <div class="form-field">
          <span>邮箱验证码 *</span>
          <AppInput v-model="emailCode" mono placeholder="邮箱验证码" inputmode="numeric"
            ariaLabel="邮箱验证码" autocomplete="one-time-code" :disabled="submitting" />
        </div>
      </template>

      <template v-else-if="step === 'register_number'">
        <div class="form-field">
          <span>绑定手机号 *</span>
          <AppInput v-model="phone" mono placeholder="+8613800138000"
            ariaLabel="绑定手机号（E.164）" autocomplete="tel" :disabled="submitting" />
          <p class="faint form-hint">
            E.164 格式（含国家码，如 +8613800138000 / +14155550123）。每账号只能绑定一个手机号，
            同一手机号不能绑多个账号；不能使用 Dial 虚拟号本身接收验证码。
          </p>
        </div>
      </template>

      <template v-else-if="step === 'verify_number'">
        <p class="faint form-hint">短信验证码已发送到绑定手机号，请输入短信验证码完成注册。</p>
        <div class="form-field">
          <span>短信验证码 *</span>
          <AppInput v-model="smsCode" mono placeholder="短信验证码" inputmode="numeric"
            ariaLabel="短信验证码" autocomplete="one-time-code" :disabled="submitting" />
        </div>
      </template>

      <div class="form-actions">
        <AppButton variant="ghost" :disabled="submitting" @click="emit('back')">
          <template #icon><Icon name="arrowLeft" :size="15" /></template>返回
        </AppButton>
        <AppButton variant="ghost" :disabled="submitting" @click="emit('close')">稍后继续</AppButton>
        <AppButton type="submit" variant="primary" :loading="submitting">{{ submitLabel }}</AppButton>
      </div>
      <p class="faint form-hint">可随时关闭弹窗中断，pending 账号会保留在账号清单，点「继续注册」续跑。</p>
    </form>

    <div v-else class="guided-done" role="status">
      <Icon name="checkCircle" :size="23" />
      <div>
        <p><strong>Dial 注册完成，账号已激活。</strong></p>
        <dl class="done-lines">
          <div><dt>邮箱</dt><dd class="mono">{{ resultAccount?.email || email }}</dd></div>
          <div v-if="resultPhone"><dt>号码</dt><dd class="mono">{{ resultPhone }}</dd></div>
          <div v-if="resultBalance !== null"><dt>余额</dt><dd class="mono">${{ resultBalance.toFixed(2) }}</dd></div>
        </dl>
        <p v-if="syncError" class="notice warn">号码同步未完成（{{ syncError }}），可在账号清单点「同步号码」重试。</p>
        <p v-else-if="!resultPhone" class="faint form-hint">号码可能还在开通中，稍后在账号清单点「同步号码」查看。</p>
        <p class="faint form-hint">注册即领取号码，无需选号。月租 $1.50 自动从余额扣费续期；余额变负后 7 天宽限（期间可用），宽限结束仍负则释放且不可恢复，充值回正重置宽限。真实到期=余额耗尽+7 天宽限，倒计时在号码详情查看。</p>
      </div>
      <div class="form-actions">
        <AppButton variant="primary" @click="emit('close')">完成</AppButton>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import AppButton from '@/components/AppButton.vue'
import AppInput from '@/components/AppInput.vue'
import Icon from '@/components/Icon.vue'
import type { DialGuidedState } from '@/composables/useDialGuided'
import { DIAL_GUIDED_STEPS } from '@/utils/dial'

const props = defineProps<{ state: DialGuidedState }>()
const emit = defineEmits<{ back: []; close: [] }>()
const {
  step, email, coupon, emailCode, phone, smsCode, submitting,
  error, notice, paused, resultAccount, resultPhone, resultBalance,
  syncError, submitCurrent,
} = props.state

const stepIndex = computed(() =>
  Math.max(0, DIAL_GUIDED_STEPS.findIndex((entry) => entry.key === step.value)))
const submitLabel = computed(() => ({
  coupon: paused.value ? '填入 coupon 继续' : '发送邮箱验证码',
  verify_email: '验证邮箱',
  register_number: '发送短信验证码',
  verify_number: '完成注册',
  done: '完成',
}[step.value]))
</script>

<style scoped>
.guided { display: grid; gap: 12px; min-width: 0; overflow-wrap: anywhere; }
.guided-steps {
  display: flex; flex-wrap: wrap; gap: 4px 14px; margin: 0; padding: 0; list-style: none;
  color: var(--ink-3); font-size: var(--fs-12, 12px);
}
.guided-steps li { display: inline-flex; align-items: center; gap: 5px; min-height: 30px; }
.guided-steps li span {
  display: inline-grid; place-items: center; width: 20px; height: 20px; border-radius: 50%;
  border: 1px solid var(--line-strong); font-size: var(--fs-11, 11px);
}
.guided-steps li.current { color: var(--acc); font-weight: 700; }
.guided-steps li.current span { border-color: var(--acc); background: var(--acc-soft); }
.guided-steps li.done { color: var(--ink-2); }
.guided-form { display: grid; gap: 12px; }
.form-hint { font-size: var(--fs-12, 12px); }
.guided .notice { align-items: flex-start; }
.guided .notice > svg { flex: none; margin-top: 2px; }
.guided-done { display: grid; gap: 10px; }
.guided-done > svg { color: var(--ok); }
.done-lines { display: grid; gap: 4px; margin: 6px 0; }
.done-lines > div { display: flex; flex-wrap: wrap; gap: 4px 12px; }
.done-lines dt { color: var(--ink-3); font-size: var(--fs-12, 12px); min-width: 3em; }
.done-lines dd { margin: 0; font-weight: 650; }
@media (pointer: coarse) { .form-actions .btn { min-height: 44px; } }
</style>

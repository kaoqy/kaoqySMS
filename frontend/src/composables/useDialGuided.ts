import { ref } from 'vue'
import { apiGet, apiPost, ApiError } from '@/api/client'
import type { Account, AccountDetail, DialGuidedResult } from '@/api/types'
import type { MessageApi } from '@/feedback'
import {
  buildDialStartPayload, dialNextStep, dialStepForRegisterState, normalizeE164,
  validateE164, validateGuidedCode, validateGuidedEmail, type DialGuidedStep,
} from '@/utils/dial'

/**
 * Dial guided 注册向导状态：邮箱(+coupon) → 邮箱验证码 → 绑定手机号 →
 * 短信验证码 → 完成。pending 账号可中断续跑（openFor 按 register_state
 * 跳步）。code/coupon 只存内存 ref，reset/关闭即清空，绝不落 localStorage，
 * 也不回显到任何提示文案。
 */
export function useDialGuided(deps: { load: () => Promise<void>; message: MessageApi }) {
  const { load, message } = deps
  const step = ref<DialGuidedStep>('coupon')
  const accountId = ref<number | null>(null)
  const email = ref('')
  const coupon = ref('')
  const emailCode = ref('')
  const phone = ref('')
  const smsCode = ref('')
  const submitting = ref(false)
  const error = ref('')
  /** 后端 message（403 注册暂停、验证码已发送等），原样展示。 */
  const notice = ref('')
  const paused = ref(false)
  const resultAccount = ref<Account | null>(null)
  const resultPhone = ref('')
  const resultBalance = ref<number | null>(null)
  const syncError = ref('')
  let version = 0

  function reset() {
    version++
    step.value = 'coupon'
    accountId.value = null
    email.value = ''
    coupon.value = ''
    emailCode.value = ''
    phone.value = ''
    smsCode.value = ''
    submitting.value = false
    error.value = ''
    notice.value = ''
    paused.value = false
    resultAccount.value = null
    resultPhone.value = ''
    resultBalance.value = null
    syncError.value = ''
  }

  /** 新开向导（可选预填手动表单里已填的邮箱）。 */
  function startFresh(prefillEmail = '') {
    reset()
    email.value = prefillEmail.trim()
  }

  /** pending 账号续跑：按 register_state 跳到对应步，邮箱锁定展示。 */
  function openFor(account: Account) {
    reset()
    accountId.value = account.id
    email.value = account.email
    step.value = dialStepForRegisterState(account.register_state) ?? 'coupon'
    paused.value = account.register_state === 'dial_pending_coupon'
    if (paused.value) {
      notice.value = 'Dial 当前暂停新注册（需 coupon）：账号已保留为 pending，填入 coupon 后重新提交即可继续。'
    }
  }

  async function applyResult(data: DialGuidedResult, ticket: number) {
    accountId.value = data.account_id
    resultAccount.value = data.account
    notice.value = data.message ?? ''
    paused.value = data.next_step === 'coupon'
      || data.register_state === 'dial_pending_coupon'
    syncError.value = data.sync_error ?? ''
    step.value = dialNextStep(data, step.value)
    // code 用完即清，不留在表单状态里。
    emailCode.value = ''
    smsCode.value = ''
    if (paused.value) coupon.value = ''
    if (step.value === 'done') {
      resultBalance.value = data.sync?.balance ?? data.account.balance ?? null
      message.success('Dial 注册完成，账号已激活')
      // 展示号码：同步结果不带号码，读账号详情拿已同步号码（失败不阻塞）。
      try {
        const detail = await apiGet<AccountDetail>(`/admin/accounts/${data.account_id}`)
        if (ticket === version) {
          resultPhone.value = detail.numbers[0]?.phone_display ?? ''
          if (resultBalance.value === null) resultBalance.value = detail.balance
        }
      } catch { /* 号码展示失败时只显示余额/账号 */ }
    }
    await load()
  }

  async function run(action: () => Promise<DialGuidedResult>) {
    if (submitting.value) return
    const ticket = version
    submitting.value = true
    error.value = ''
    try {
      const data = await action()
      if (ticket !== version) return
      await applyResult(data, ticket)
    } catch (err) {
      if (ticket !== version) return
      error.value = err instanceof ApiError ? err.message : 'Dial 注册请求失败，请稍后重试'
      // 403 注册暂停也可能以错误形式返回：账号已留 pending，明确提示补 coupon。
      if (err instanceof ApiError && (err.status === 403 || err.code === '403')) {
        paused.value = true
        step.value = 'coupon'
        notice.value = 'Dial 当前暂停新注册（需 coupon）：账号已保留为 pending，拿到 coupon 后用同一邮箱再次提交。'
        await load()
      }
    } finally {
      if (ticket === version) submitting.value = false
    }
  }

  async function submitStart() {
    const invalid = validateGuidedEmail(email.value)
    if (invalid) { error.value = invalid; return }
    await run(() => apiPost<DialGuidedResult>(
      '/admin/accounts/dial/register/start',
      buildDialStartPayload(email.value, coupon.value)))
  }

  async function submitEmailCode() {
    if (accountId.value === null) { step.value = 'coupon'; return }
    const invalid = validateGuidedCode(emailCode.value, '邮箱验证码')
    if (invalid) { error.value = invalid; return }
    const id = accountId.value
    await run(() => apiPost<DialGuidedResult>(
      '/admin/accounts/dial/register/verify-email',
      { account_id: id, code: emailCode.value.trim() }))
  }

  async function submitPhone() {
    if (accountId.value === null) { step.value = 'coupon'; return }
    const invalid = validateE164(phone.value)
    if (invalid) { error.value = invalid; return }
    const id = accountId.value
    await run(() => apiPost<DialGuidedResult>(
      '/admin/accounts/dial/register/register-number',
      { account_id: id, phone_number: normalizeE164(phone.value) }))
  }

  async function submitSmsCode() {
    if (accountId.value === null) { step.value = 'coupon'; return }
    const invalid = validateGuidedCode(smsCode.value, '短信验证码')
    if (invalid) { error.value = invalid; return }
    const id = accountId.value
    await run(() => apiPost<DialGuidedResult>(
      '/admin/accounts/dial/register/verify-number',
      { account_id: id, code: smsCode.value.trim() }))
  }

  function submitCurrent() {
    if (step.value === 'coupon') return submitStart()
    if (step.value === 'verify_email') return submitEmailCode()
    if (step.value === 'register_number') return submitPhone()
    if (step.value === 'verify_number') return submitSmsCode()
    return Promise.resolve()
  }

  return {
    step, accountId, email, coupon, emailCode, phone, smsCode,
    submitting, error, notice, paused, resultAccount, resultPhone,
    resultBalance, syncError,
    reset, startFresh, openFor, submitCurrent,
    submitStart, submitEmailCode, submitPhone, submitSmsCode,
  }
}

export type DialGuidedState = ReturnType<typeof useDialGuided>

import { computed, ref, watch } from 'vue'
import { apiGet, apiPost, ApiError } from '@/api/client'
import type { AdminProxy } from '@/api/proxyTypes'
import type {
  Account, AccountPassword, AddAccountResult, Provider, ProviderMode, ProxyMode,
} from '@/api/types'
import type { MessageApi } from '@/feedback'
import type { ProvidersState } from './useProviders'
import {
  buildAddAccountPayload, fieldsForMode, initialFieldValues, providerById,
  providerModes, validateFieldValues, validateProxyChoice,
} from '@/utils/providers'
import { formProxyChoices, formProxyHintText, manualResultNotice } from './accounts/accountLogic'

export type AddAccountStep = 'provider' | 'mode' | 'form'

/**
 * 账号表单弹窗：添加账号子弹窗流程（选上游插件 → 选添加方式 → 动态表单）、
 * 查看明文密码，以及代理池下拉清单。
 * 关闭添加弹窗即清掉全部字段值（含 secret）；密码读取用 pwdVersion
 * 丢弃关闭后到达的响应（语义与原页面一致）。
 */
export function useAccountForms(deps: {
  load: () => Promise<void>
  message: MessageApi
  providerState: ProvidersState
}) {
  const { load, message, providerState } = deps
  const showPwd = ref(false)
  const pwdLoading = ref(false)
  const pwdError = ref('')
  const pwd = ref<AccountPassword | null>(null)
  const pwdTarget = ref<Account | null>(null)

  const showAdd = ref(false)
  const addStep = ref<AddAccountStep>('provider')
  const selectedProviderId = ref('')
  const addMode = ref<ProviderMode | ''>('')
  const fieldValues = ref<Record<string, string>>({})
  const addCount = ref(1)
  const addTryLogin = ref(true)
  const proxyMode = ref<ProxyMode>('none')
  const proxyId = ref('')
  const submitting = ref(false)
  const addError = ref('')
  /** 已初始化表单的 provider:mode，返回上一步再进入同一表单时保留已填内容。 */
  let formKey = ''

  const formProxies = ref<AdminProxy[]>([])
  const formProxyLoading = ref(false)
  const formProxyError = ref('')
  const formProxyHint = computed(() => formProxyHintText(formProxyError.value, formProxyLoading.value))
  let pwdVersion = 0

  const selectedProvider = computed(() =>
    providerById(providerState.providers.value, selectedProviderId.value))
  const availableModes = computed(() => providerModes(selectedProvider.value))
  const descriptors = computed(() => addMode.value
    ? fieldsForMode(selectedProvider.value, addMode.value)
    : [])

  function openPassword(a: Account) {
    pwdTarget.value = a
    showPwd.value = true
  }

  async function fetchPassword() {
    if (!showPwd.value || !pwdTarget.value || pwdLoading.value) return
    const version = ++pwdVersion
    pwdLoading.value = true
    pwdError.value = ''
    try {
      const data = await apiGet<AccountPassword>(`/admin/accounts/${pwdTarget.value.id}/password`)
      if (version === pwdVersion) pwd.value = data
    } catch (err) {
      if (version === pwdVersion) pwdError.value = err instanceof ApiError ? err.message : '读取密码失败'
    } finally {
      if (version === pwdVersion) pwdLoading.value = false
    }
  }

  watch(showPwd, (open) => {
    if (open) return
    pwdVersion++
    pwd.value = null
    pwdTarget.value = null
    pwdError.value = ''
    pwdLoading.value = false
  }, { flush: 'sync' })

  async function loadFormProxies() {
    if (formProxyLoading.value) return
    formProxyLoading.value = true
    formProxyError.value = ''
    try {
      const data = await apiGet<{ items: AdminProxy[] }>('/admin/proxies', { page: 1, size: 200 })
      formProxies.value = data.items
    } catch (err) {
      formProxyError.value = err instanceof ApiError ? err.message : '读取代理失败，默认直连。'
      formProxies.value = []
    } finally {
      formProxyLoading.value = false
    }
  }

  function proxyChoices(selected: string) {
    return formProxyChoices(formProxies.value, selected)
  }

  function openAdd() {
    addStep.value = 'provider'
    selectedProviderId.value = ''
    addMode.value = ''
    fieldValues.value = {}
    formKey = ''
    addCount.value = 1
    addTryLogin.value = true
    proxyMode.value = 'none'
    proxyId.value = ''
    addError.value = ''
    showAdd.value = true
    void providerState.load()
    void loadFormProxies()
  }

  /** 停用插件不可选（后端也会以 PROVIDER_DISABLED 拒绝新增）。 */
  function chooseProvider(provider: Provider) {
    if (!provider.enabled || submitting.value) return
    if (selectedProviderId.value !== provider.id) {
      selectedProviderId.value = provider.id
      addMode.value = ''
      fieldValues.value = {}
      formKey = ''
    }
    addError.value = ''
    addStep.value = 'mode'
  }

  function chooseMode(mode: ProviderMode) {
    if (submitting.value || !availableModes.value.includes(mode)) return
    addMode.value = mode
    const key = `${selectedProviderId.value}:${mode}`
    if (formKey !== key) {
      fieldValues.value = initialFieldValues(descriptors.value)
      formKey = key
    }
    addError.value = ''
    addStep.value = 'form'
  }

  function backStep() {
    if (submitting.value) return
    addError.value = ''
    if (addStep.value === 'form') addStep.value = 'mode'
    else if (addStep.value === 'mode') addStep.value = 'provider'
  }

  function setFieldValue(name: string, value: string) {
    fieldValues.value = { ...fieldValues.value, [name]: value }
  }

  watch(showAdd, (open) => {
    if (open) return
    // 关闭即清字段值，secret 不留在内存里的表单状态中。
    fieldValues.value = {}
    formKey = ''
    addError.value = ''
  }, { flush: 'sync' })

  async function submitAdd() {
    if (submitting.value || !selectedProvider.value || !addMode.value) return
    const invalid = validateFieldValues(descriptors.value, fieldValues.value)
      || validateProxyChoice(proxyMode.value, proxyId.value)
    if (invalid) {
      addError.value = invalid
      return
    }
    submitting.value = true
    addError.value = ''
    const providerName = selectedProvider.value.name
    const mode = addMode.value
    const tryLogin = addTryLogin.value
    try {
      const data = await apiPost<AddAccountResult>('/admin/accounts/add', buildAddAccountPayload({
        providerId: selectedProviderId.value,
        mode,
        descriptors: descriptors.value,
        values: fieldValues.value,
        count: addCount.value,
        tryLogin,
        proxyMode: proxyMode.value,
        proxyId: proxyId.value,
      }))
      showAdd.value = false
      if (mode === 'manual') {
        const notice = manualResultNotice(data, tryLogin)
        const text = `${providerName}：${notice.text}`
        if (notice.tone === 'warning') message.warning(text)
        else message.success(text)
      } else {
        message.success(`${providerName} 注册任务已提交，可在账号清单查看进度`)
      }
      await load()
      // 账号计数变了，插件清单强制刷新一次（筛选/卡片计数保持准确）。
      void providerState.load(true)
    } catch (err) {
      addError.value = err instanceof ApiError ? err.message : '添加账号失败'
    } finally {
      submitting.value = false
    }
  }

  return {
    showPwd, pwdLoading, pwdError, pwd, pwdTarget, openPassword, fetchPassword,
    showAdd, addStep, selectedProviderId, selectedProvider, availableModes,
    addMode, descriptors, fieldValues, setFieldValue,
    addCount, addTryLogin, proxyMode, proxyId,
    submitting, addError, openAdd, chooseProvider, chooseMode, backStep, submitAdd,
    providerState,
    formProxyLoading, formProxyHint, formProxyChoices: proxyChoices,
  }
}

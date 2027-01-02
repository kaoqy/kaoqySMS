import type {
  Provider, ProviderAccountField, ProviderCountry, ProviderMode, ProxyMode,
} from '../api/types'

/**
 * 上游插件纯逻辑（无框架依赖，tests/providers.test.cjs 直接加载）：
 * 能力/模式文案、添加账号表单声明映射与校验、代理三选一校验与载荷组装、
 * 按 provider 分组（号码清单/选号账号分组共用）。
 * 契约见 docs/PROVIDERS.md「API 契约」。
 */

export const DEFAULT_PROVIDER_ID = 'kitesim'

/** 行数据 provider 缺失（旧后端）时按 kitesim 兜底，与后端迁移回填一致。 */
export function providerIdOf(row: { provider?: string | null } | null | undefined): string {
  return row?.provider?.trim() || DEFAULT_PROVIDER_ID
}

const CAPABILITY_LABELS: Record<string, string> = {
  auto_register: '自动注册',
  manual_account: '手动添加',
  available_numbers: '选号',
  packages: '套餐',
  buy: '购买',
  renew: '续费',
  payment: '支付',
  sms_poll: '短信轮询',
  sms_send: '发送短信',
  keepalive: '保活',
  balance: '余额',
  sync_numbers: '同步号码',
  proxy: '代理',
}

/** 能力标签：未知能力原样展示，不丢弃后端新声明。 */
export function capabilityLabel(capability: string): string {
  return CAPABILITY_LABELS[capability] ?? capability
}

export function capabilityLabels(provider: Pick<Provider, 'capabilities'>): string[] {
  return (provider.capabilities ?? []).map(capabilityLabel)
}

export const MODE_LABELS: Record<ProviderMode, string> = {
  auto: '自动注册',
  manual: '手动添加',
}

export const MODE_HINTS: Record<ProviderMode, string> = {
  auto: '后台自动创建上游账号并登录，提交后在账号清单查看进度。',
  manual: '录入已有上游账号凭据，可选择添加后立即尝试登录。',
}

/** 插件支持的添加模式（只认 auto/manual，未知模式不渲染入口）。 */
export function providerModes(provider: Pick<Provider, 'modes'> | null | undefined): ProviderMode[] {
  const modes = provider?.modes ?? []
  return (['auto', 'manual'] as ProviderMode[]).filter((mode) => modes.includes(mode))
}

export function providerById(
  providers: readonly Provider[], id: string | null | undefined,
): Provider | undefined {
  return providers.find((provider) => provider.id === id)
}

/** 展示名：优先插件声明名，列表未加载/未知插件时回落 id 本身。 */
export function providerDisplayName(
  providers: readonly Provider[], id: string | null | undefined,
): string {
  const key = id?.trim() || DEFAULT_PROVIDER_ID
  return providerById(providers, key)?.name || key
}

/** 筛选选项：全部上游 + 各插件（停用插件仍可筛选，标注已停用）。 */
export function providerFilterOptions(
  providers: readonly Provider[], selected = '',
): { value: string; label: string }[] {
  const options = [{ value: '', label: '全部上游' }]
  for (const provider of providers) {
    options.push({
      value: provider.id,
      label: provider.enabled ? provider.name : `${provider.name}（已停用）`,
    })
  }
  // URL 里带了未知/已下线插件时保留可见选项，避免筛选值无对应入口可清除。
  if (selected && !options.some((option) => option.value === selected)) {
    options.push({ value: selected, label: selected })
  }
  return options
}

export interface ProviderGroup<T> {
  providerId: string
  name: string
  enabled: boolean | null
  items: T[]
}

/**
 * 按 provider 分组：顺序按插件列表声明，未知插件排在已知之后（按首次出现），
 * 组内保持原顺序（清单排序不被打乱）。空组不产生。
 */
export function groupByProvider<T extends { provider?: string | null }>(
  rows: readonly T[], providers: readonly Provider[],
): ProviderGroup<T>[] {
  const groups = new Map<string, ProviderGroup<T>>()
  for (const row of rows) {
    const id = providerIdOf(row)
    let group = groups.get(id)
    if (!group) {
      const meta = providerById(providers, id)
      group = {
        providerId: id,
        name: meta?.name || id,
        enabled: meta ? meta.enabled : null,
        items: [],
      }
      groups.set(id, group)
    }
    group.items.push(row)
  }
  const order = new Map(providers.map((provider, index) => [provider.id, index]))
  return Array.from(groups.values()).sort((a, b) =>
    (order.get(a.providerId) ?? Number.MAX_SAFE_INTEGER)
    - (order.get(b.providerId) ?? Number.MAX_SAFE_INTEGER))
}

/** 插件国家声明（代码归一化、去重）；无声明时返回空数组，调用方决定兜底。 */
export function providerCountries(
  provider: Pick<Provider, 'countries'> | null | undefined,
): ProviderCountry[] {
  const seen = new Set<string>()
  const countries: ProviderCountry[] = []
  for (const country of provider?.countries ?? []) {
    const code = (country.code ?? '').trim().toUpperCase()
    if (!code || seen.has(code)) continue
    seen.add(code)
    countries.push({
      code,
      name: country.name?.trim() || code,
      assignment: country.assignment === 'random' ? 'random' : 'selected',
    })
  }
  return countries
}

/* ---------------- 添加账号表单声明映射 ---------------- */

export type FieldControl = 'text' | 'password' | 'email' | 'select' | 'textarea'

export interface FieldDescriptor {
  name: string
  label: string
  control: FieldControl
  required: boolean
  secret: boolean
  placeholder: string
  help: string
  options: { value: string; label: string }[]
  autocomplete: string
}

const KNOWN_CONTROLS: readonly string[] = ['text', 'password', 'email', 'select', 'textarea']

/**
 * 声明 → 渲染描述：按 mode 过滤字段；secret 一律密码框（声明 type 写错也不明文展示）；
 * 未知 type 回落文本框；select 无 options 时回落文本框，避免渲染出选不了的下拉。
 */
export function fieldDescriptor(field: ProviderAccountField, mode: ProviderMode): FieldDescriptor {
  let control: FieldControl = KNOWN_CONTROLS.includes(field.type)
    ? (field.type as FieldControl)
    : 'text'
  if (field.secret) control = 'password'
  const options = (field.options ?? []).map((option) => ({
    value: String(option.value),
    label: option.label || String(option.value),
  }))
  if (control === 'select' && !options.length) control = 'text'
  return {
    name: field.name,
    label: field.label || field.name,
    control,
    required: Boolean(field.required) || (field.required_modes ?? []).includes(mode),
    secret: Boolean(field.secret) || control === 'password',
    placeholder: field.placeholder ?? '',
    help: field.help ?? '',
    options: control === 'select' ? options : [],
    autocomplete: control === 'password'
      ? 'new-password'
      : control === 'email' ? 'email' : 'off',
  }
}

/** 当前模式要渲染的字段（声明顺序即渲染顺序）。 */
export function fieldsForMode(
  provider: Pick<Provider, 'account_fields'> | null | undefined, mode: ProviderMode,
): FieldDescriptor[] {
  return (provider?.account_fields ?? [])
    .filter((field) => (field.modes ?? []).includes(mode))
    .map((field) => fieldDescriptor(field, mode))
}

/**
 * 表单初值：select 默认选第一项（与旧表单默认 CA 一致），
 * 其余为空串；必填 select 因此不会一打开就报错，可选 select 可再改回未选择。
 */
export function initialFieldValues(descriptors: readonly FieldDescriptor[]): Record<string, string> {
  const values: Record<string, string> = {}
  for (const field of descriptors) {
    values[field.name] = field.control === 'select' ? (field.options[0]?.value ?? '') : ''
  }
  return values
}

/** 前端校验（与后端声明校验对齐）：必填、select 取值范围。返回首个错误文案。 */
export function validateFieldValues(
  descriptors: readonly FieldDescriptor[], values: Record<string, string>,
): string {
  for (const field of descriptors) {
    const value = (values[field.name] ?? '').trim()
    if (!value) {
      if (field.required) return `请填写${field.label}。`
      continue
    }
    if (field.control === 'select' && !field.options.some((option) => option.value === value)) {
      return `${field.label}取值不合法，请重新选择。`
    }
    if (field.control === 'email' && !value.includes('@')) return `${field.label}格式不正确。`
  }
  return ''
}

/* ---------------- 代理三选一 ---------------- */

export const PROXY_MODE_OPTIONS: readonly { value: ProxyMode; label: string; hint: string }[] = [
  { value: 'none', label: '不使用代理', hint: '账号直连上游。' },
  { value: 'specified', label: '指定代理', hint: '从代理池中选一个固定绑定。' },
  { value: 'random', label: '随机代理', hint: '从启用的代理池随机抽取（多账号时逐个抽取）；池为空会报错，不会静默直连。' },
]

/** 代理选择校验：specified 必须选代理；none/random 不得携带 proxy_id（组装时已保证）。 */
export function validateProxyChoice(proxyMode: ProxyMode, proxyId: string): string {
  if (proxyMode === 'specified' && !proxyId) return '请选择要绑定的代理，或改选其他代理方式。'
  if (proxyMode === 'specified' && !(Number(proxyId) > 0)) return '代理选择无效，请重新选择。'
  return ''
}

/* ---------------- 添加账号载荷 ---------------- */

/** 顶层已知字段（与 AccountAddIn 对齐）；其余声明字段进 fields。 */
const TOP_LEVEL_FIELDS = new Set(['email', 'password', 'note', 'country', 'invite'])

export interface AddAccountInput {
  providerId: string
  mode: ProviderMode
  descriptors: readonly FieldDescriptor[]
  values: Record<string, string>
  /** auto 模式注册数量（平台字段，不在插件声明里）。 */
  count: number
  /** manual 模式添加后尝试登录（平台字段）。 */
  tryLogin: boolean
  proxyMode: ProxyMode
  proxyId: string
}

/**
 * 组装 POST /admin/accounts/add 载荷：
 * - 只提交当前模式声明的字段，空选填省略（password 空串在 auto 表示随机生成，同样省略）；
 * - 顶层已知字段放顶层、插件额外字段放 fields；
 * - proxy_mode 恒传，proxy_id 仅 specified 时传，避免后端冲突校验。
 */
export function buildAddAccountPayload(input: AddAccountInput): Record<string, unknown> {
  const payload: Record<string, unknown> = {
    provider: input.providerId,
    mode: input.mode,
    proxy_mode: input.proxyMode,
  }
  if (input.proxyMode === 'specified') payload.proxy_id = Number(input.proxyId)
  if (input.mode === 'auto') payload.count = input.count
  else payload.try_login = input.tryLogin
  const fields: Record<string, string> = {}
  for (const field of input.descriptors) {
    const raw = input.values[field.name] ?? ''
    // 密码不 trim（空格可能是密码的一部分）；其余字段去首尾空白后判空。
    const value = field.secret ? raw : raw.trim()
    if (!value.trim()) continue
    if (TOP_LEVEL_FIELDS.has(field.name)) payload[field.name] = value
    else fields[field.name] = value
  }
  if (Object.keys(fields).length) payload.fields = fields
  return payload
}

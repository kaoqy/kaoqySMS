// 表单校验纯逻辑：无框架依赖，runtime 测试直接加载。
// 约定：校验函数返回错误文案，空字符串表示通过。

export function required(value: string, label: string): string {
  return value.trim() ? '' : `请填写${label}`
}

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/
export function email(value: string, label = '邮箱'): string {
  const v = value.trim()
  if (!v) return `请填写${label}`
  return EMAIL_RE.test(v) ? '' : `${label}格式不正确`
}

export function minLength(value: string, min: number, label: string): string {
  return value.length >= min ? '' : `${label}至少 ${min} 位`
}

export function maxLength(value: string, max: number, label: string): string {
  return value.length <= max ? '' : `${label}最多 ${max} 位`
}

/** 密码强度粗评：0 空 / 1 弱 / 2 中 / 3 强（长度 + 字符类别） */
export function passwordStrength(value: string): 0 | 1 | 2 | 3 {
  if (!value) return 0
  const classes = [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter((re) => re.test(value)).length
  if (value.length < 8 || classes < 2) return 1
  if (value.length >= 12 && classes >= 3) return 3
  return 2
}

export function sameAs(value: string, other: string, label: string): string {
  return value === other ? '' : `两次输入的${label}不一致`
}

/** 依次执行校验，返回第一条错误（全部通过返回空串） */
export function firstError(...checks: string[]): string {
  return checks.find((c) => c !== '') ?? ''
}

/** 字段错误表 → 是否全部通过 */
export function allValid(errors: Record<string, string>): boolean {
  return Object.values(errors).every((e) => e === '')
}

/** CA/US 选号的纯逻辑：国家选择、分组与筛选（无框架依赖，可单测）。 */

export type CountryCode = 'CA' | 'US'

export interface CountryMeta {
  code: CountryCode
  name: string
  english: string
}

/** 固定顺序 CA → US，保证请求参数、分组与摘要展示稳定。 */
export const COUNTRIES: readonly CountryMeta[] = [
  { code: 'CA', name: '加拿大', english: 'Canada' },
  { code: 'US', name: '美国', english: 'United States' },
]

export const COUNTRY_OPTIONS = COUNTRIES.map((c) => ({
  label: `${c.name} ${c.code}`,
  value: c.code as string,
}))

export function normalizeCountryCode(value: string | null | undefined): string {
  return (value ?? '').trim().toUpperCase()
}

export function isCountryCode(value: string | null | undefined): value is CountryCode {
  return COUNTRIES.some((c) => c.code === normalizeCountryCode(value))
}

export function countryMeta(code: string | null | undefined): CountryMeta | undefined {
  const normalized = normalizeCountryCode(code)
  return COUNTRIES.find((c) => c.code === normalized)
}

/** 未知国家代码原样展示，避免把后端新国家误标成 CA/US。 */
export function countryName(code: string | null | undefined): string {
  return countryMeta(code)?.name ?? (normalizeCountryCode(code) || '未知国家')
}

export function countryLabel(code: string | null | undefined): string {
  const normalized = normalizeCountryCode(code)
  const meta = countryMeta(normalized)
  return meta ? `${meta.name} ${meta.code}` : normalized || '未知国家'
}

/** 按 CA、US 的固定顺序去重；空选择回落为双开，调用方无需再兜底。 */
export function normalizeCountries(selected: readonly string[]): CountryCode[] {
  const picked = COUNTRIES.map((c) => c.code).filter((code) =>
    selected.some((value) => normalizeCountryCode(value) === code),
  )
  return picked.length ? picked : COUNTRIES.map((c) => c.code)
}

/** 切换一个国家；至少保留一个，取消最后一个时返回原选择（新数组）。 */
export function toggleCountry(selected: readonly string[], code: string): CountryCode[] {
  const current = normalizeCountries(selected)
  const target = normalizeCountryCode(code)
  if (!isCountryCode(target)) return current
  if (!current.includes(target)) return normalizeCountries([...current, target])
  if (current.length === 1) return current
  return current.filter((value) => value !== target)
}

/** 请求参数值，如 `CA,US`。 */
export function countriesParam(selected: readonly string[]): string {
  return normalizeCountries(selected).join(',')
}

export interface CandidateLike {
  phone_number: string
  phone_display?: string | null
  country_code?: string | null
}

export interface CountryBatchLike {
  country_code: string
  count?: number | null
  error?: string | null
}

export interface CandidateGroup<T extends CandidateLike> {
  code: string
  name: string
  label: string
  /** 筛选后本组号码。 */
  items: T[]
  /** 筛选前本组号码数（优先后端 count，缺失时用 items 实际数）。 */
  total: number
  /** 该国拉取失败原因（partial 成功时仍展示其余国家）。 */
  error: string | null
}

/** 同一号码在不同国家下也不能撞 key。 */
export function candidateKey(candidate: CandidateLike): string {
  return `${normalizeCountryCode(candidate.country_code) || '??'}:${candidate.phone_number}`
}

/**
 * 筛选匹配：号码数字、展示号码、国家代码/国名/英文名。
 * 多个词以空格分隔且需全部命中，如 `CA 613`、`美国 212`。
 */
export function candidateMatches(candidate: CandidateLike, query: string): boolean {
  const terms = query.trim().toLowerCase().split(/\s+/).filter(Boolean)
  if (!terms.length) return true
  const code = normalizeCountryCode(candidate.country_code)
  const meta = countryMeta(code)
  const haystack = [
    candidate.phone_number,
    candidate.phone_display ?? '',
    code,
    meta?.name ?? '',
    meta?.english ?? '',
  ].join(' ').toLowerCase()
  const digits = candidate.phone_number.replace(/\D/g, '')
  return terms.every((term) => {
    if (haystack.includes(term)) return true
    const termDigits = term.replace(/\D/g, '')
    return !!termDigits && digits.includes(termDigits)
  })
}

/**
 * 按国家分组：请求国家即使 0 个或失败也保留组头（数量/错误可见）；
 * 后端多返回的国家排在 CA/US 之后，不丢弃。
 */
export function groupCandidates<T extends CandidateLike>(
  items: readonly T[],
  batches: readonly CountryBatchLike[] | null | undefined,
  selected: readonly string[],
  query = '',
): CandidateGroup<T>[] {
  const batchByCode = new Map<string, CountryBatchLike>()
  for (const batch of batches ?? []) {
    const code = normalizeCountryCode(batch.country_code)
    if (code && !batchByCode.has(code)) batchByCode.set(code, batch)
  }
  const codes: string[] = [...normalizeCountries(selected)]
  for (const code of batchByCode.keys()) if (!codes.includes(code)) codes.push(code)
  for (const item of items) {
    const code = normalizeCountryCode(item.country_code)
    if (code && !codes.includes(code)) codes.push(code)
  }
  return codes.map((code) => {
    const own = items.filter((item) => normalizeCountryCode(item.country_code) === code)
    const batch = batchByCode.get(code)
    const error = batch?.error?.trim() ? batch.error.trim() : null
    return {
      code,
      name: countryName(code),
      label: countryLabel(code),
      items: own.filter((item) => candidateMatches(item, query)),
      total: typeof batch?.count === 'number' && Number.isFinite(batch.count)
        ? Math.max(0, batch.count)
        : own.length,
      error,
    }
  })
}

/** 默认选中第一个有可购套餐的号码；都没有时退到第一个（仍可查看）。 */
export function pickDefaultCandidate<T extends CandidateLike>(
  items: readonly T[],
  hasPackage: (candidate: T) => boolean,
): T | undefined {
  return items.find(hasPackage) ?? items[0]
}

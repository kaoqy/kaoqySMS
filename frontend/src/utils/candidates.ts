/** CA/US/AU 选号的纯逻辑：国家选择、随机分配、分组与筛选（无框架依赖，可单测）。 */

export type CountryCode = 'CA' | 'US' | 'AU'

/**
 * 分配方式：CA 挑具体号码（selected）；US/AU 上游随机分配（random），
 * 候选项不带具体号码，下单时 phone_number 传空字符串，支付后才确认号码。
 */
export type Assignment = 'selected' | 'random'

export interface CountryMeta {
  code: CountryCode
  name: string
  english: string
  /** 该国上游的分配方式（与后端 countries[].assignment 对应）。 */
  assignment: Assignment
  /** 筛选别名，如澳洲。 */
  aliases: readonly string[]
}

/** 固定顺序 CA → US → AU，保证请求参数、分组与摘要展示稳定。 */
export const COUNTRIES: readonly CountryMeta[] = [
  { code: 'CA', name: '加拿大', english: 'Canada', assignment: 'selected', aliases: [] },
  { code: 'US', name: '美国', english: 'United States', assignment: 'random', aliases: [] },
  { code: 'AU', name: '澳大利亚', english: 'Australia', assignment: 'random', aliases: ['澳洲'] },
]

export const COUNTRY_OPTIONS = COUNTRIES.map((c) => ({
  label: `${c.name} ${c.code}`,
  value: c.code as string,
}))

/** 默认三国同屏。 */
export const DEFAULT_SELECTED_COUNTRIES: CountryCode[] = COUNTRIES.map((c) => c.code)

export const RANDOM_LABEL = '随机分配'
export const RANDOM_SUMMARY = '随机分配（支付后确认）'
export const RANDOM_HINT = '号码由系统随机分配，不可挑选具体号码，支付后确认。'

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

/** 未知国家代码原样展示，避免把后端新国家误标成已知国家。 */
export function countryName(code: string | null | undefined): string {
  return countryMeta(code)?.name ?? (normalizeCountryCode(code) || '未知国家')
}

export function countryLabel(code: string | null | undefined): string {
  const normalized = normalizeCountryCode(code)
  const meta = countryMeta(normalized)
  return meta ? `${meta.name} ${meta.code}` : normalized || '未知国家'
}

/** 该国是否为随机分配（US/AU）；未知国家返回 false。 */
export function isRandomCountry(code: string | null | undefined): boolean {
  return countryMeta(code)?.assignment === 'random'
}

/** 该国的分配方式；未知国家返回 undefined。 */
export function assignmentForCountry(code: string | null | undefined): Assignment | undefined {
  return countryMeta(code)?.assignment
}

export function normalizeAssignment(value: string | null | undefined): Assignment | undefined {
  const normalized = (value ?? '').trim().toLowerCase()
  return normalized === 'random' || normalized === 'selected' ? normalized : undefined
}

/** 按 CA、US、AU 的固定顺序去重；空选择回落为三国全开，调用方无需再兜底。 */
export function normalizeCountries(selected: readonly string[]): CountryCode[] {
  const picked = COUNTRIES.map((c) => c.code).filter((code) =>
    selected.some((value) => normalizeCountryCode(value) === code),
  )
  return picked.length ? picked : [...DEFAULT_SELECTED_COUNTRIES]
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

/** 请求参数值，如 `CA,US,AU`。 */
export function countriesParam(selected: readonly string[]): string {
  return normalizeCountries(selected).join(',')
}

export interface CandidateLike {
  /** 随机分配（US/AU）时为空字符串，不代表具体号码。 */
  phone_number: string
  phone_display?: string | null
  country_code?: string | null
  assignment?: string | null
}

export interface CountryBatchLike {
  country_code: string
  count?: number | null
  available_count?: number | null
  assignment?: string | null
  error?: string | null
}

/**
 * 候选项的分配方式：优先后端 assignment；缺失时空号码视为随机，
 * 有具体号码视为挑选（兼容旧后端返回具体 US 号码）。
 */
export function candidateAssignment(candidate: CandidateLike): Assignment {
  return normalizeAssignment(candidate.assignment)
    ?? (candidate.phone_number.trim() ? 'selected' : 'random')
}

export function isRandomCandidate(candidate: CandidateLike): boolean {
  return candidateAssignment(candidate) === 'random'
}

/** 下单 phone_number：随机分配传空字符串，挑选传具体号码。 */
export function orderPhoneNumber(candidate: CandidateLike): string {
  return isRandomCandidate(candidate) ? '' : candidate.phone_number
}

export interface CandidateGroup<T extends CandidateLike> {
  code: string
  name: string
  label: string
  /** 本组分配方式（优先后端批次，其次国家语义，再看候选项）。 */
  assignment: Assignment
  /** 筛选后本组候选项。 */
  items: T[]
  /** 筛选前本组候选项数（优先后端 count，缺失时用 items 实际数）。 */
  total: number
  /** 后端给出的可分配数量（随机组用）；缺失为 null。 */
  availableCount: number | null
  /** 该国拉取失败原因（partial 成功时仍展示其余国家）。 */
  error: string | null
}

/** 国家 + 分配方式 + 号码：US/AU 随机项号码同为空也不能撞 key。 */
export function candidateKey(candidate: CandidateLike): string {
  const code = normalizeCountryCode(candidate.country_code) || '??'
  return `${code}:${candidateAssignment(candidate)}:${candidate.phone_number.trim() || 'random'}`
}

/**
 * 筛选匹配：号码数字、展示号码、国家代码/国名/英文名/别名，随机项另可搜「随机」。
 * 多个词以空格分隔且需全部命中，如 `CA 613`、`澳大利亚`、`随机`。
 */
export function candidateMatches(candidate: CandidateLike, query: string): boolean {
  const terms = query.trim().toLowerCase().split(/\s+/).filter(Boolean)
  if (!terms.length) return true
  const code = normalizeCountryCode(candidate.country_code)
  const meta = countryMeta(code)
  const random = isRandomCandidate(candidate)
  const haystack = [
    candidate.phone_number,
    candidate.phone_display ?? '',
    code,
    meta?.name ?? '',
    meta?.english ?? '',
    ...(meta?.aliases ?? []),
    random ? `${RANDOM_LABEL} random` : '',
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
 * 后端多返回的国家排在 CA/US/AU 之后，不丢弃。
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
    const assignment = normalizeAssignment(batch?.assignment)
      ?? (own.length ? candidateAssignment(own[0]) : undefined)
      ?? assignmentForCountry(code)
      ?? 'selected'
    return {
      code,
      name: countryName(code),
      label: countryLabel(code),
      assignment,
      items: own.filter((item) => candidateMatches(item, query)),
      total: typeof batch?.count === 'number' && Number.isFinite(batch.count)
        ? Math.max(0, batch.count)
        : own.length,
      availableCount: typeof batch?.available_count === 'number' && Number.isFinite(batch.available_count)
        ? Math.max(0, batch.available_count)
        : null,
      error,
    }
  })
}

/** 默认选中第一个有可购套餐的候选项；都没有时退到第一个（仍可查看）。 */
export function pickDefaultCandidate<T extends CandidateLike>(
  items: readonly T[],
  hasPackage: (candidate: T) => boolean,
): T | undefined {
  return items.find(hasPackage) ?? items[0]
}

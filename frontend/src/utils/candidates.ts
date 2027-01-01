/** 选号纯逻辑：国家选择、随机分配、分组与筛选（无框架依赖，可单测）。
 * 默认国家集为内置 CA/US/AU；传入插件 countries 声明后按声明泛化（v0.3.0）。 */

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

/** 插件 countries 声明的最小形态（ProviderCountry 可直接传入）。 */
export interface CountryOptionLike {
  code: string
  name?: string
  assignment?: string
  english?: string
  aliases?: readonly string[]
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
/** 随机项卡片标题：先说清是随机分配，再说清号码在购买后才定。 */
export const RANDOM_CARD_TITLE = '随机分配 · 购买后随机分配号码'
export const RANDOM_SUMMARY = '随机分配（支付后确认）'
/** buy_price 为 null/未知时的价格文案，绝不显示 $0 或 -- 冒充已知价格。 */
export const PRICE_UNKNOWN_LABEL = '价格以支付页为准'
/** 随机项 packages 为空时的套餐文案：仍可下单，套餐由后端/支付页确认。 */
export const PACKAGE_UNKNOWN_LABEL = '套餐以支付页为准'

export function normalizeCountryCode(value: string | null | undefined): string {
  return (value ?? '').trim().toUpperCase()
}

export function isCountryCode(
  value: string | null | undefined,
  available: readonly CountryOptionLike[] = COUNTRIES,
): boolean {
  return available.some((c) => normalizeCountryCode(c.code) === normalizeCountryCode(value)
    && normalizeCountryCode(value) !== '')
}

export function countryMeta(
  code: string | null | undefined,
  available: readonly CountryOptionLike[] = COUNTRIES,
): (CountryOptionLike & { code: string; name: string; assignment: Assignment }) | undefined {
  const normalized = normalizeCountryCode(code)
  const found = available.find((c) => normalizeCountryCode(c.code) === normalized)
    // 插件声明里没有的已知国家仍能解析国名（如候选项多返回的国家）。
    ?? COUNTRIES.find((c) => c.code === normalized)
  if (!found) return undefined
  return {
    ...found,
    code: normalized,
    name: found.name?.trim() || normalized,
    assignment: normalizeAssignment(found.assignment) ?? 'selected',
  }
}

/** 未知国家代码原样展示，避免把后端新国家误标成已知国家。 */
export function countryName(
  code: string | null | undefined, available?: readonly CountryOptionLike[],
): string {
  return countryMeta(code, available)?.name ?? (normalizeCountryCode(code) || '未知国家')
}

export function countryLabel(
  code: string | null | undefined, available?: readonly CountryOptionLike[],
): string {
  const normalized = normalizeCountryCode(code)
  const meta = countryMeta(normalized, available)
  return meta ? `${meta.name} ${meta.code}` : normalized || '未知国家'
}

/** 该国是否为随机分配；未知国家返回 false。 */
export function isRandomCountry(
  code: string | null | undefined, available?: readonly CountryOptionLike[],
): boolean {
  return countryMeta(code, available)?.assignment === 'random'
}

/** 该国的分配方式；未知国家返回 undefined。 */
export function assignmentForCountry(
  code: string | null | undefined, available?: readonly CountryOptionLike[],
): Assignment | undefined {
  return countryMeta(code, available)?.assignment
}

export function normalizeAssignment(value: string | null | undefined): Assignment | undefined {
  const normalized = (value ?? '').trim().toLowerCase()
  return normalized === 'random' || normalized === 'selected' ? normalized : undefined
}

/**
 * 按可用国家声明顺序去重；空选择回落为声明全开，调用方无需再兜底。
 * 声明为空（插件未声明国家）时返回空数组，不臆造国家。
 */
export function normalizeCountries(
  selected: readonly string[],
  available: readonly CountryOptionLike[] = COUNTRIES,
): string[] {
  const codes: string[] = []
  for (const country of available) {
    const code = normalizeCountryCode(country.code)
    if (code && !codes.includes(code)) codes.push(code)
  }
  const picked = codes.filter((code) =>
    selected.some((value) => normalizeCountryCode(value) === code),
  )
  return picked.length ? picked : codes
}

/** 切换一个国家；至少保留一个，取消最后一个时返回原选择（新数组）。 */
export function toggleCountry(
  selected: readonly string[], code: string,
  available: readonly CountryOptionLike[] = COUNTRIES,
): string[] {
  const current = normalizeCountries(selected, available)
  const target = normalizeCountryCode(code)
  if (!isCountryCode(target, available)) return current
  if (!current.includes(target)) return normalizeCountries([...current, target], available)
  if (current.length === 1) return current
  return current.filter((value) => value !== target)
}

/** 请求参数值，如 `CA,US,AU`。 */
export function countriesParam(
  selected: readonly string[],
  available: readonly CountryOptionLike[] = COUNTRIES,
): string {
  return normalizeCountries(selected, available).join(',')
}

export interface PackageLike {
  id: string
  /** null/缺失表示价格未知（随机项常见），展示「价格以支付页为准」。 */
  buy_price?: number | null
  already_bought?: boolean
}

export interface CandidateLike {
  /** 随机分配（US/AU）时为空字符串，不代表具体号码。 */
  phone_number: string
  phone_display?: string | null
  country_code?: string | null
  assignment?: string | null
  /** null/缺失表示价格未知，不得当作 0 元展示。 */
  buy_price?: number | null
  /** 随机项可能为空数组：不代表不可购，下单时 package_id 不传。 */
  packages?: readonly PackageLike[] | null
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

/**
 * 价格是否已知：只有正的有限数才算已知。null/undefined/NaN/0/负数一律未知，
 * 避免把后端「价格未知」渲染成 $0 误导下单（真实免费套餐不在此契约内）。
 */
export function isKnownPrice(value: number | null | undefined): value is number {
  return typeof value === 'number' && Number.isFinite(value) && value > 0
}

/** 价格文案：已知走调用方格式化，未知统一「价格以支付页为准」。 */
export function priceLabel(
  value: number | null | undefined,
  format: (value: number) => string,
): string {
  return isKnownPrice(value) ? format(value) : PRICE_UNKNOWN_LABEL
}

/** 未购买、可下单的套餐（packages 缺失/为空时为 []）。 */
export function buyablePackages(candidate: CandidateLike): PackageLike[] {
  return (candidate.packages ?? []).filter((p) => !p.already_bought)
}

export function hasBuyablePackage(candidate: CandidateLike): boolean {
  return buyablePackages(candidate).length > 0
}

/**
 * 候选项是否可选/可下单：随机项即使 packages 为空也可下单
 * （package_id 不传，由后端选最低价或报 NO_PACKAGE，前端不拦截）；
 * 挑选项（CA）仍必须有可购套餐。
 */
export function isOrderableCandidate(candidate: CandidateLike): boolean {
  return isRandomCandidate(candidate) || hasBuyablePackage(candidate)
}

/** 套餐摘要文案：随机项无套餐时说清以支付页为准，而不是「暂不可购」。 */
export function packageSummaryLabel(candidate: CandidateLike): string {
  const count = buyablePackages(candidate).length
  if (count) return `${count} 个可选套餐`
  return isRandomCandidate(candidate) ? PACKAGE_UNKNOWN_LABEL : '暂无可购买套餐'
}

/**
 * 下单要传的 package_id：选中了可购套餐就传它；随机项没选/无套餐时返回
 * undefined（请求体省略该字段）；挑选项没选套餐也返回 undefined，
 * 但 canOrderCandidate 会拦住挑选项，不会真的发出。
 */
export function orderPackageId(
  candidate: CandidateLike,
  selectedPackageId: string | null | undefined,
): string | undefined {
  const picked = buyablePackages(candidate).find((p) => p.id === selectedPackageId)
  return picked?.id
}

/** 当前选择能否下单：随机项恒可（套餐可空），挑选项必须选中可购套餐。 */
export function canOrderCandidate(
  candidate: CandidateLike | null | undefined,
  selectedPackageId: string | null | undefined,
): boolean {
  if (!candidate) return false
  if (isRandomCandidate(candidate)) return true
  return orderPackageId(candidate, selectedPackageId) !== undefined
}

/**
 * 旧后端把「将为用户随机分配号码」塞进 countries[].error 的防御识别：
 * 含「随机分配」且不带失败语义的文案是提示、不是拉取失败，
 * 前端降级为随机分配卡片，不显示红色失败。真失败（超时/失败/不可用等）不命中。
 */
export function isRandomAssignmentNotice(error: string | null | undefined): boolean {
  const text = (error ?? '').trim()
  if (!text.includes('随机分配')) return false
  return !/(失败|超时|错误|异常|不可用|无法|暂无|售罄|没有可用)/.test(text)
}

/**
 * 需要前端补一张随机分配卡的国家：旧后端只在 error 里给了随机分配提示、
 * 没返回候选项，且该国本就是随机分配。补卡后可正常选中下单（package_id 不传）。
 */
export function randomFallbackCountries(
  items: readonly CandidateLike[],
  batches: readonly CountryBatchLike[] | null | undefined,
  selected: readonly string[],
  available: readonly CountryOptionLike[] = COUNTRIES,
): string[] {
  const wanted = new Set(normalizeCountries(selected, available))
  const codes: string[] = []
  for (const batch of batches ?? []) {
    const code = normalizeCountryCode(batch.country_code)
    if (!code || !wanted.has(code) || codes.includes(code)) continue
    if (!isRandomAssignmentNotice(batch.error)) continue
    const assignment = normalizeAssignment(batch.assignment) ?? assignmentForCountry(code, available)
    if (assignment !== 'random') continue
    if (items.some((item) => normalizeCountryCode(item.country_code) === code)) continue
    codes.push(code)
  }
  return codes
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
export function candidateMatches(
  candidate: CandidateLike, query: string,
  available: readonly CountryOptionLike[] = COUNTRIES,
): boolean {
  const terms = query.trim().toLowerCase().split(/\s+/).filter(Boolean)
  if (!terms.length) return true
  const code = normalizeCountryCode(candidate.country_code)
  const meta = countryMeta(code, available)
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
  available: readonly CountryOptionLike[] = COUNTRIES,
): CandidateGroup<T>[] {
  const batchByCode = new Map<string, CountryBatchLike>()
  for (const batch of batches ?? []) {
    const code = normalizeCountryCode(batch.country_code)
    if (code && !batchByCode.has(code)) batchByCode.set(code, batch)
  }
  const codes: string[] = [...normalizeCountries(selected, available)]
  for (const code of batchByCode.keys()) if (!codes.includes(code)) codes.push(code)
  for (const item of items) {
    const code = normalizeCountryCode(item.country_code)
    if (code && !codes.includes(code)) codes.push(code)
  }
  return codes.map((code) => {
    const own = items.filter((item) => normalizeCountryCode(item.country_code) === code)
    const batch = batchByCode.get(code)
    // 旧后端把随机分配提示写进 error：不是失败，降级为随机组正常展示。
    const rawError = batch?.error?.trim() ? batch.error.trim() : null
    const error = isRandomAssignmentNotice(rawError) ? null : rawError
    const assignment = normalizeAssignment(batch?.assignment)
      ?? (own.length ? candidateAssignment(own[0]) : undefined)
      ?? assignmentForCountry(code, available)
      ?? 'selected'
    return {
      code,
      name: countryName(code, available),
      label: countryLabel(code, available),
      assignment,
      items: own.filter((item) => candidateMatches(item, query, available)),
      // 前端补的随机卡不在后端 count 里，total 至少覆盖实际候选项数。
      total: typeof batch?.count === 'number' && Number.isFinite(batch.count)
        ? Math.max(0, batch.count, own.length)
        : own.length,
      availableCount: typeof batch?.available_count === 'number' && Number.isFinite(batch.available_count)
        ? Math.max(0, batch.available_count)
        : null,
      error,
    }
  })
}

/** 默认选中第一个可下单的候选项（随机项无套餐也算）；都没有时退到第一个（仍可查看）。 */
export function pickDefaultCandidate<T extends CandidateLike>(
  items: readonly T[],
  isOrderable: (candidate: T) => boolean,
): T | undefined {
  return items.find(isOrderable) ?? items[0]
}

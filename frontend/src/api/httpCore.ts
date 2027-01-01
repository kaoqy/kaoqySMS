/**
 * 请求层纯逻辑（无框架依赖，可被 runtime 测试直接加载）。
 * client.ts 在此之上做 fetch、去重、缓存与重试编排。
 */

export type QueryValue = string | number | boolean | null | undefined | Array<string | number | boolean>

/** 把 params 拼到 url：跳过 null/undefined，数组展开为重复键，已有 ? 时用 &。 */
export function buildUrl(url: string, params?: Record<string, QueryValue>): string {
  if (!params) return url
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === null || value === undefined) continue
    if (Array.isArray(value)) {
      for (const item of value) search.append(key, String(item))
    } else {
      search.append(key, String(value))
    }
  }
  const qs = search.toString()
  if (!qs) return url
  return `${url}${url.includes('?') ? '&' : '?'}${qs}`
}

/** GET 去重/缓存键：方法 + 完整 URL（含参数顺序归一化前的原始形态）。 */
export function requestKey(method: string, url: string): string {
  return `${method.toUpperCase()} ${url}`
}

/**
 * 是否值得自动重试：只对幂等 GET 的网络错误与网关类状态重试。
 * 429 不重试（交给上层冷却逻辑），4xx 业务错误不重试，写操作永不自动重试，
 * 避免重复下单/重复扣费。
 */
export function shouldRetry(method: string, status: number, attempt: number, maxRetries = 2): boolean {
  if (method.toUpperCase() !== 'GET') return false
  if (attempt >= maxRetries) return false
  return status === 0 || status === 502 || status === 503 || status === 504
}

/** 指数退避 + 全抖动；rand 注入便于测试。attempt 从 0 起。 */
export function retryDelayMs(attempt: number, rand: () => number = Math.random): number {
  const base = Math.min(4000, 350 * 2 ** attempt)
  return Math.round(base / 2 + rand() * (base / 2))
}

/** 缓存条目是否仍新鲜。 */
export function isFresh(storedAt: number, ttlMs: number, now = Date.now()): boolean {
  return ttlMs > 0 && now - storedAt < ttlMs
}

/** 写操作后失效哪些缓存键：同资源前缀（去掉尾部 id 段前的路径）全部失效。 */
export function cachePrefixesForMutation(url: string): string[] {
  const path = url.split('?')[0].replace(/\/+$/, '')
  const segments = path.split('/').filter(Boolean)
  const prefixes: string[] = []
  for (let i = segments.length; i >= Math.min(2, segments.length); i--) {
    prefixes.push(`/${segments.slice(0, i).join('/')}`)
  }
  return prefixes
}

/**
 * 是否为后台会话过期：/admin/*（登录接口除外）返回 401 且错误码为鉴权类。
 * 站点用户 401 不走这里，避免把前台用户踢去管理员登录页。
 */
export function isAdminSessionExpired(url: string, status: number, code: string): boolean {
  if (status !== 401) return false
  if (code !== 'AUTH_REQUIRED' && code !== 'AUTH_FAILED') return false
  const path = url.split('?')[0]
  return path.startsWith('/admin/') && path !== '/admin/login'
}

export function keyMatchesPrefixes(key: string, prefixes: string[]): boolean {
  const url = key.slice(key.indexOf(' ') + 1)
  const path = url.split('?')[0]
  return prefixes.some((p) => path === p || path.startsWith(`${p}/`))
}

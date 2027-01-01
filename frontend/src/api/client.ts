import { readRetryAfter } from '@/utils/refresh'
import {
  buildUrl,
  cachePrefixesForMutation,
  isAdminSessionExpired,
  isFresh,
  keyMatchesPrefixes,
  requestKey,
  retryDelayMs,
  shouldRetry,
  type QueryValue,
} from './httpCore'

export interface ApiResult<T> { ok: true; data: T }
export interface ApiFailure { ok: false; error: { code: string; message: string } }

export class ApiError extends Error {
  code: string
  status: number
  retryAfter: number | null
  constructor(code: string, message: string, status = 0, retryAfter: number | null = null) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.status = status
    this.retryAfter = retryAfter
  }
}

export interface RequestOptions {
  /** 外部取消信号（页面卸载/新请求取代旧请求时用）。 */
  signal?: AbortSignal
  /** GET 缓存毫秒数；0/未传 = 不缓存。仅用于低频变化的目录类数据。 */
  cacheTtlMs?: number
  /** GET 自动重试次数上限，默认 2；传 0 关闭。 */
  retries?: number
  timeoutMs?: number
}

const DEFAULT_TIMEOUT_MS = 60_000
const inflight = new Map<string, Promise<unknown>>()
const cache = new Map<string, { at: number; value: unknown }>()

type UnauthorizedHandler = () => void
let unauthorizedHandler: UnauthorizedHandler | null = null
let lastUnauthorizedAt = 0

/** 路由层注册：后台会话过期时统一提示并跳登录（带回跳）。 */
export function setAdminUnauthorizedHandler(handler: UnauthorizedHandler | null): void {
  unauthorizedHandler = handler
}

function notifyAdminUnauthorized(url: string, err: unknown): void {
  if (!unauthorizedHandler || !(err instanceof ApiError)) return
  if (!isAdminSessionExpired(url, err.status, err.code)) return
  // 并发请求同时 401 只处理一次，避免重复 toast/跳转。
  const now = Date.now()
  if (now - lastUnauthorizedAt < 5000) return
  lastUnauthorizedAt = now
  clearApiCache()
  unauthorizedHandler()
}

function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) return reject(signal.reason ?? new DOMException('Aborted', 'AbortError'))
    const timer = setTimeout(resolve, ms)
    signal?.addEventListener('abort', () => {
      clearTimeout(timer)
      reject(signal.reason ?? new DOMException('Aborted', 'AbortError'))
    }, { once: true })
  })
}

async function fetchOnce<T>(
  method: string,
  url: string,
  body: unknown,
  options: RequestOptions,
): Promise<T> {
  const timeout = new AbortController()
  const timer = setTimeout(() => timeout.abort(new DOMException('请求超时', 'TimeoutError')), options.timeoutMs ?? DEFAULT_TIMEOUT_MS)
  const signal = options.signal
    ? AbortSignal.any([options.signal, timeout.signal])
    : timeout.signal
  let resp: Response
  try {
    resp = await fetch(`/api${url}`, {
      method,
      credentials: 'include',
      signal,
      headers: {
        'X-Requested-With': 'fetch',
        ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch (err) {
    if (options.signal?.aborted) throw err
    if (timeout.signal.aborted) throw new ApiError('TIMEOUT', '请求超时，请稍后重试', 0)
    throw new ApiError('NETWORK', err instanceof Error ? err.message : '网络错误', 0)
  } finally {
    clearTimeout(timer)
  }

  const payload = (await resp.json().catch(() => null)) as ApiResult<T> | ApiFailure | null
  if (resp.ok && payload && payload.ok) return payload.data
  const retryAfter = resp.status === 429 ? readRetryAfter(resp.headers.get('retry-after') ?? undefined) : null
  if (payload && payload.ok === false && payload.error) {
    throw new ApiError(payload.error.code, payload.error.message, resp.status, retryAfter)
  }
  if (resp.status === 429) throw new ApiError('RATE_LIMITED', '请求过于频繁', resp.status, retryAfter)
  throw new ApiError('NETWORK', `请求失败（HTTP ${resp.status}）`, resp.status, retryAfter)
}

async function request<T>(method: string, url: string, body: unknown, options: RequestOptions = {}): Promise<T> {
  const maxRetries = options.retries ?? 2
  for (let attempt = 0; ; attempt++) {
    try {
      const value = await fetchOnce<T>(method, url, body, options)
      if (method !== 'GET') invalidateCache(url)
      return value
    } catch (err) {
      const status = err instanceof ApiError ? err.status : -1
      if (options.signal?.aborted || !shouldRetry(method, status, attempt, maxRetries)) {
        notifyAdminUnauthorized(url, err)
        throw err
      }
      await sleep(retryDelayMs(attempt), options.signal)
    }
  }
}

function invalidateCache(mutationUrl: string): void {
  const prefixes = cachePrefixesForMutation(mutationUrl)
  for (const key of [...cache.keys()]) {
    if (keyMatchesPrefixes(key, prefixes)) cache.delete(key)
  }
}

/** 手动失效全部 GET 缓存（登出/切换账号时）。 */
export function clearApiCache(): void {
  cache.clear()
}

export async function apiGet<T>(
  url: string,
  params?: Record<string, QueryValue>,
  options: RequestOptions = {},
): Promise<T> {
  const full = buildUrl(url, params)
  const key = requestKey('GET', full)
  const ttl = options.cacheTtlMs ?? 0
  if (ttl > 0) {
    const hit = cache.get(key)
    if (hit && isFresh(hit.at, ttl)) return hit.value as T
  }
  // 同一 GET 并发去重：多组件同时挂载/轮询撞车只发一次。
  // 带外部 signal 的请求不共享，避免一个调用方取消误伤其他调用方。
  if (!options.signal) {
    const pending = inflight.get(key)
    if (pending) return pending as Promise<T>
    const promise = request<T>('GET', full, undefined, options)
      .then((value) => {
        if (ttl > 0) cache.set(key, { at: Date.now(), value })
        return value
      })
      .finally(() => inflight.delete(key))
    inflight.set(key, promise)
    return promise
  }
  const value = await request<T>('GET', full, undefined, options)
  if (ttl > 0) cache.set(key, { at: Date.now(), value })
  return value
}

export function apiPost<T>(url: string, body?: unknown, options?: RequestOptions): Promise<T> {
  return request<T>('POST', url, body ?? {}, options)
}

export function apiPut<T>(url: string, body?: unknown, options?: RequestOptions): Promise<T> {
  return request<T>('PUT', url, body ?? {}, options)
}

export function apiPatch<T>(url: string, body?: unknown, options?: RequestOptions): Promise<T> {
  return request<T>('PATCH', url, body ?? {}, options)
}

export function apiDelete<T>(url: string, options?: RequestOptions): Promise<T> {
  return request<T>('DELETE', url, undefined, options)
}


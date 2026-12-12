import axios, { AxiosError } from 'axios'
import { useMessage } from 'naive-ui'
import { readRetryAfter } from '@/utils/refresh'

export interface ApiResult<T> { ok: boolean; data: T }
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

const http = axios.create({
  baseURL: '/api',
  withCredentials: true,
  timeout: 60000,
  headers: { 'X-Requested-With': 'fetch' },
})

http.interceptors.response.use(
  (resp) => resp,
  (error: AxiosError<ApiFailure>) => {
    const body = error.response?.data
    const status = error.response?.status ?? 0
    const retryAfter = status === 429 ? readRetryAfter(error.response?.headers['retry-after']) : null
    if (body && body.ok === false && body.error) {
      return Promise.reject(new ApiError(body.error.code, body.error.message, status, retryAfter))
    }
    if (status === 429) return Promise.reject(new ApiError('RATE_LIMITED', '请求过于频繁', status, retryAfter))
    return Promise.reject(new ApiError('NETWORK', error.message, status))
  },
)

export async function apiGet<T>(url: string, params?: Record<string, unknown>): Promise<T> {
  const resp = await http.get<ApiResult<T>>(url, { params })
  return resp.data.data
}

export async function apiPost<T>(url: string, body?: unknown): Promise<T> {
  const resp = await http.post<ApiResult<T>>(url, body ?? {})
  return resp.data.data
}

export async function apiPut<T>(url: string, body?: unknown): Promise<T> {
  const resp = await http.put<ApiResult<T>>(url, body ?? {})
  return resp.data.data
}

export async function apiPatch<T>(url: string, body?: unknown): Promise<T> {
  const resp = await http.patch<ApiResult<T>>(url, body ?? {})
  return resp.data.data
}

export async function apiDelete<T>(url: string): Promise<T> {
  const resp = await http.delete<ApiResult<T>>(url)
  return resp.data.data
}

/** 统一的错误提示（模板里用 try/catch + toastError） */
export function useToast() {
  const message = useMessage()
  return (err: unknown, fallback = '操作失败') => {
    const msg = err instanceof ApiError ? `${err.message}（${err.code}）` : fallback
    message.error(msg)
  }
}

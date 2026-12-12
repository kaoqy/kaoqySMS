import axios, { AxiosError } from 'axios'
import { useMessage } from 'naive-ui'

export interface ApiResult<T> { ok: boolean; data: T }
export interface ApiFailure { ok: false; error: { code: string; message: string } }

export class ApiError extends Error {
  code: string
  status: number
  constructor(code: string, message: string, status = 0) {
    super(message)
    this.code = code
    this.status = status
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
    if (body && body.ok === false && body.error) {
      return Promise.reject(new ApiError(body.error.code, body.error.message,
        error.response?.status ?? 0))
    }
    return Promise.reject(new ApiError('NETWORK', error.message,
      error.response?.status ?? 0))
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

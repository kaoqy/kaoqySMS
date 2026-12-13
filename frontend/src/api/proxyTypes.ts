export type ProxyStatus = 'active' | 'disabled'

export interface AdminProxy {
  id: number
  name: string
  scheme: 'socks5' | 'http' | 'https'
  host: string
  port: number
  status: ProxyStatus
  note: string | null
  created_at: string | null
  has_auth: boolean
}

export interface AccountProxyBinding {
  proxy_id: number | null
  proxy: AdminProxy | null
}

export type ProxyTestResult = { ok: true } | { ok: false; error: string }

export interface ProxySubscriptionResult {
  imported: number
  skipped: number
  total: number
  unsupported?: number
  socks5?: number
  http?: number
}

export function proxyEndpoint(proxy: Pick<AdminProxy, 'host' | 'port'>) {
  return `${proxy.host.includes(':') ? `[${proxy.host}]` : proxy.host}:${proxy.port}`
}

export function proxySchemeLabel(proxy: Pick<AdminProxy, 'scheme'>) {
  return proxy.scheme === 'socks5' ? 'SOCKS5' : proxy.scheme.toUpperCase()
}

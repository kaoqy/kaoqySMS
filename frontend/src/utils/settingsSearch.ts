/**
 * 设置页搜索索引：分组标题 + 常见字段/同义词，输入关键词定位到分组。
 * 纯逻辑无框架依赖，runtime 测试直接加载。
 */

export interface SettingsSection {
  id: string
  label: string
  keywords: string[]
}

export const SETTINGS_SECTIONS: SettingsSection[] = [
  { id: 'settings-telegram', label: 'Telegram 推送', keywords: ['telegram', 'tg', 'bot', '机器人', '推送', '通知', 'chat id', '日报', '短信推送'] },
  { id: 'settings-oauth', label: 'NodeLoc 登录', keywords: ['nodeloc', 'oauth', '第三方登录', '回调', 'callback', 'client id', 'issuer'] },
  { id: 'settings-register', label: '注册限制', keywords: ['注册', '限流', '频率', 'ip', '验证码', '站点'] },
  { id: 'settings-turnstile', label: 'Turnstile 人机验证', keywords: ['turnstile', 'cloudflare', 'cf', '人机验证', '旋转门', 'site key'] },
  { id: 'settings-mail', label: '邮箱服务', keywords: ['邮箱', 'mail', '邮件', '注册邮箱', 'smtp'] },
  { id: 'settings-schedule', label: '轮询与保活', keywords: ['轮询', '保活', '间隔', 'poll', 'keepalive', '调度', '限流', '刷新'] },
  { id: 'settings-upstream', label: '上游参数', keywords: ['上游', 'kitesim', '套餐', '支付', '支付宝', '并发', '请求限制'] },
  { id: 'settings-mcp', label: 'MCP 与接口', keywords: ['mcp', 'api key', '接口', 'agent', '密钥'] },
  { id: 'settings-providers', label: '上游插件', keywords: ['上游', '插件', 'provider', 'kitesim', '启用', '停用', '启停'] },
  { id: 'settings-ops', label: '运维与备份', keywords: ['运维', '备份', '恢复', '自检', '健康', '磁盘', 'backup', 'restore', 'ops'] },
  { id: 'settings-password', label: '管理员密码', keywords: ['密码', 'password', '管理员', '修改密码', '安全'] },
]

export function searchSettings(query: string): SettingsSection[] {
  const q = query.trim().toLowerCase()
  if (!q) return []
  const terms = q.split(/\s+/).filter(Boolean)
  return SETTINGS_SECTIONS
    .map((section) => {
      const haystack = [section.label, ...section.keywords].join(' ').toLowerCase()
      const score = terms.reduce((sum, term) => {
        if (section.label.toLowerCase().includes(term)) return sum + 3
        if (section.keywords.some((k) => k.toLowerCase() === term)) return sum + 2
        if (haystack.includes(term)) return sum + 1
        return sum - 10
      }, 0)
      return { section, score }
    })
    .filter(({ score }) => score > 0)
    .sort((a, b) => b.score - a.score)
    .map(({ section }) => section)
}

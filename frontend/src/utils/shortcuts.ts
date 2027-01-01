// 键盘快捷键纯逻辑：g + 字母两段式导航（类 GitHub），输入框内不触发。

export const GOTO_KEYS: Record<string, string> = {
  d: '/admin',
  n: '/admin/numbers',
  a: '/admin/accounts',
  o: '/admin/orders/new',
  r: '/admin/orders',
  s: '/admin/settings',
  l: '/admin/logs',
}

export function isTypingTarget(target: EventTarget | null): boolean {
  if (typeof HTMLElement === 'undefined' || !(target instanceof HTMLElement)) return false
  return target.isContentEditable ||
    ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName)
}

/**
 * 两段式快捷键状态机：喂入按键，返回要跳转的路径（无则 null）。
 * pending 表示上一键是 g 且在有效期内。
 */
export function nextGoto(pending: boolean, key: string): { pending: boolean; to: string | null } {
  const k = key.toLowerCase()
  if (pending) {
    const to = GOTO_KEYS[k]
    return { pending: false, to: to ?? null }
  }
  return { pending: k === 'g', to: null }
}

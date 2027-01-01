import { reactive } from 'vue'

/**
 * 轻量反馈系统（替代 Naive UI 的 message/dialog）。
 * 整个应用此前只用到 toast 与确认框，却为此打包了完整组件库；
 * 这里用约 200 行实现同等语义：队列上限、自动消失、aria-live、
 * 确认框焦点管理与异步确认 loading。API 与旧 useMessage/useDialog 兼容，
 * 调用方只需换 import 路径。
 */

export type ToastTone = 'success' | 'error' | 'warning' | 'info'

export interface ToastAction {
  label: string
  run: () => void | Promise<void>
}

export interface ToastItem {
  id: number
  tone: ToastTone
  text: string
  leaving: boolean
  action?: ToastAction
  actionBusy?: boolean
}

export interface ConfirmOptions {
  title: string
  content?: string
  positiveText?: string
  negativeText?: string
  /** 危险操作：确认按钮用 danger 样式，默认焦点落在取消上。 */
  danger?: boolean
  onPositiveClick?: () => void | Promise<void>
  onNegativeClick?: () => void
}

export interface ConfirmState extends Required<Omit<ConfirmOptions, 'onPositiveClick' | 'onNegativeClick'>> {
  id: number
  busy: boolean
  onPositiveClick?: ConfirmOptions['onPositiveClick']
  onNegativeClick?: ConfirmOptions['onNegativeClick']
  resolve: (ok: boolean) => void
}

const MAX_TOASTS = 3
const TOAST_MS = 3400
/** 带撤销等动作的 toast 给足反应时间。 */
const ACTION_TOAST_MS = 6500
const LEAVE_MS = 180

let nextId = 1
const timers = new Map<number, ReturnType<typeof setTimeout>>()

export const feedbackState = reactive<{
  toasts: ToastItem[]
  confirm: ConfirmState | null
}>({ toasts: [], confirm: null })

const confirmQueue: ConfirmState[] = []

function dismissToast(id: number): void {
  const item = feedbackState.toasts.find((t) => t.id === id)
  if (!item || item.leaving) return
  item.leaving = true
  const old = timers.get(id)
  if (old) clearTimeout(old)
  timers.set(id, setTimeout(() => {
    feedbackState.toasts = feedbackState.toasts.filter((t) => t.id !== id)
    timers.delete(id)
  }, LEAVE_MS))
}

export function pushToast(tone: ToastTone, text: string, action?: ToastAction): void {
  const clean = String(text ?? '').trim()
  if (!clean) return
  const ttl = action ? ACTION_TOAST_MS : TOAST_MS
  // 同文案去重：轮询/重试场景避免刷屏，刷新已有条目的计时即可。
  // 带动作的 toast 不与无动作的合并，避免撤销入口被吞。
  const dup = feedbackState.toasts.find(
    (t) => t.tone === tone && t.text === clean && !t.leaving && Boolean(t.action) === Boolean(action),
  )
  if (dup) {
    if (action) dup.action = action
    const old = timers.get(dup.id)
    if (old) clearTimeout(old)
    timers.set(dup.id, setTimeout(() => dismissToast(dup.id), ttl))
    return
  }
  const item: ToastItem = { id: nextId++, tone, text: clean, leaving: false, action }
  feedbackState.toasts.push(item)
  while (feedbackState.toasts.filter((t) => !t.leaving).length > MAX_TOASTS) {
    const oldest = feedbackState.toasts.find((t) => !t.leaving && !t.action)
      ?? feedbackState.toasts.find((t) => !t.leaving)
    if (!oldest) break
    dismissToast(oldest.id)
  }
  timers.set(item.id, setTimeout(() => dismissToast(item.id), ttl))
}

export function closeToast(id: number): void {
  dismissToast(id)
}

/** 悬停/聚焦时暂停自动消失，移开后恢复（给撤销按钮留操作时间）。 */
export function pauseToast(id: number): void {
  const old = timers.get(id)
  if (old) clearTimeout(old)
  timers.delete(id)
}

export function resumeToast(id: number): void {
  const item = feedbackState.toasts.find((t) => t.id === id)
  if (!item || item.leaving || timers.has(id)) return
  timers.set(id, setTimeout(() => dismissToast(id), item.action ? ACTION_TOAST_MS : TOAST_MS))
}

/** 执行 toast 动作（撤销等）；成功后关闭，失败保留并恢复计时。 */
export async function runToastAction(id: number): Promise<void> {
  const item = feedbackState.toasts.find((t) => t.id === id)
  if (!item?.action || item.actionBusy) return
  item.actionBusy = true
  pauseToast(id)
  try {
    await item.action.run()
    dismissToast(id)
  } catch {
    item.actionBusy = false
    resumeToast(id)
  }
}

export interface MessageApi {
  success: (text: string) => void
  error: (text: string) => void
  warning: (text: string) => void
  info: (text: string) => void
  /** 成功提示 + 撤销按钮（乐观更新的回滚入口）。 */
  undo: (text: string, run: () => void | Promise<void>) => void
}

const messageApi: MessageApi = {
  success: (t) => pushToast('success', t),
  error: (t) => pushToast('error', t),
  warning: (t) => pushToast('warning', t),
  info: (t) => pushToast('info', t),
  undo: (t, run) => pushToast('success', t, { label: '撤销', run }),
}

export function useMessage(): MessageApi {
  return messageApi
}

function showNextConfirm(): void {
  if (feedbackState.confirm || confirmQueue.length === 0) return
  feedbackState.confirm = confirmQueue.shift() ?? null
}

/** 打开确认框；返回 Promise<boolean>，同时兼容 onPositiveClick 回调风格。 */
export function confirmDialog(options: ConfirmOptions): Promise<boolean> {
  return new Promise<boolean>((resolve) => {
    confirmQueue.push({
      id: nextId++,
      title: options.title,
      content: options.content ?? '',
      positiveText: options.positiveText ?? '确定',
      negativeText: options.negativeText ?? '取消',
      danger: options.danger ?? true,
      busy: false,
      onPositiveClick: options.onPositiveClick,
      onNegativeClick: options.onNegativeClick,
      resolve,
    })
    showNextConfirm()
  })
}

/** 由 FeedbackHost 调用：确认（等待异步回调完成才关闭，失败保留弹窗）。 */
export async function settleConfirm(ok: boolean): Promise<void> {
  const current = feedbackState.confirm
  if (!current || current.busy) return
  if (ok && current.onPositiveClick) {
    current.busy = true
    try {
      await current.onPositiveClick()
    } catch {
      current.busy = false
      return // 回调内部已 toast 报错；保留弹窗让用户决定重试或取消
    }
    current.busy = false
  }
  if (!ok) current.onNegativeClick?.()
  feedbackState.confirm = null
  current.resolve(ok)
  showNextConfirm()
}

export interface DialogApi {
  warning: (options: ConfirmOptions) => Promise<boolean>
  error: (options: ConfirmOptions) => Promise<boolean>
  info: (options: ConfirmOptions) => Promise<boolean>
  success: (options: ConfirmOptions) => Promise<boolean>
}

const dialogApi: DialogApi = {
  warning: (o) => confirmDialog(o),
  error: (o) => confirmDialog(o),
  info: (o) => confirmDialog({ danger: false, ...o }),
  success: (o) => confirmDialog({ danger: false, ...o }),
}

export function useDialog(): DialogApi {
  return dialogApi
}

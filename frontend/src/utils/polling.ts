/**
 * Visibility-aware polling helper.
 *
 * Rules:
 * - the interval only exists while the document is visible (hidden tabs do not wake up);
 * - returning to the tab fires `onResume` immediately and restarts the interval;
 * - a tick / resume that returns a promise is awaited: no overlapping requests while one is
 *   still in flight, and a late answer after `stop()` never invokes `tick` again;
 * - `start()` / `stop()` are idempotent and safe to call from component lifecycle hooks.
 *
 * `visibility` and `timers` are injectable so the logic can be tested under Node without a DOM.
 */

export interface VisibilitySource {
  hidden(): boolean
  /** Subscribe to visibility changes; returns the unsubscribe function. */
  subscribe(listener: () => void): () => void
}

export interface PollerTimers {
  setInterval(handler: () => void, ms: number): number
  clearInterval(handle: number): void
}

export type PollerTask = () => void | Promise<unknown>

export interface VisibilityPollerOptions {
  intervalMs: number
  tick: PollerTask
  onResume?: PollerTask
  visibility?: VisibilitySource
  timers?: PollerTimers
}

export interface VisibilityPoller {
  readonly running: boolean
  /** True while a tick / resume promise is still pending. */
  readonly busy: boolean
  start(): void
  stop(): void
}

function browserVisibility(): VisibilitySource {
  return {
    hidden: () => document.hidden,
    subscribe: (listener) => {
      document.addEventListener('visibilitychange', listener)
      return () => document.removeEventListener('visibilitychange', listener)
    },
  }
}

function browserTimers(): PollerTimers {
  return {
    setInterval: (handler, ms) => window.setInterval(handler, ms),
    clearInterval: (handle) => window.clearInterval(handle),
  }
}

export function createVisibilityPoller(options: VisibilityPollerOptions): VisibilityPoller {
  const visibility = options.visibility ?? browserVisibility()
  const timers = options.timers ?? browserTimers()
  let handle: number | undefined
  let unsubscribe: (() => void) | undefined
  let running = false
  let inFlight = false

  function clear() {
    if (handle === undefined) return
    timers.clearInterval(handle)
    handle = undefined
  }

  /** Run one task at a time. A promise result blocks further ticks until it settles. */
  function run(task: PollerTask) {
    if (inFlight) return
    let result: void | Promise<unknown>
    try {
      result = task()
    } catch {
      return
    }
    if (result && typeof (result as PromiseLike<unknown>).then === 'function') {
      inFlight = true
      Promise.resolve(result).then(
        () => { inFlight = false },
        () => { inFlight = false },
      )
    }
  }

  function schedule() {
    clear()
    if (!running || visibility.hidden()) return
    handle = timers.setInterval(() => {
      // The tab may have been hidden between two ticks; never poll in the background.
      if (!running || visibility.hidden()) return
      run(options.tick)
    }, options.intervalMs)
  }

  function onVisibility() {
    if (!running) return
    if (visibility.hidden()) {
      clear()
      return
    }
    if (options.onResume) run(options.onResume)
    schedule()
  }

  return {
    get running() {
      return running
    },
    get busy() {
      return inFlight
    },
    start() {
      if (running) return
      running = true
      unsubscribe = visibility.subscribe(onVisibility)
      schedule()
    },
    stop() {
      if (!running) return
      running = false
      clear()
      unsubscribe?.()
      unsubscribe = undefined
    },
  }
}

import { computed, ref } from 'vue'

export type ThemeMode = 'dark' | 'light'
// Keep the saved keys from v0.1.2 so existing theme preferences still work.
export type AccentKey = 'aurora' | 'sunset' | 'mint'
interface ThemeState { mode: ThemeMode; accent: AccentKey }
const STORAGE_KEY = 'kaoqysms_theme'
const MEDIA_QUERY = '(prefers-color-scheme: dark)'

export const ACCENTS = [
  { key: 'aurora', label: '松绿', swatch: 'var(--accent-forest)' },
  { key: 'sunset', label: '陶红', swatch: 'var(--accent-clay)' },
  { key: 'mint', label: '水蓝', swatch: 'var(--accent-water)' },
] as const
export const MODES = [
  { key: 'light', label: '明亮' },
  { key: 'dark', label: '深色' },
] as const

function systemMode(): ThemeMode {
  return typeof window !== 'undefined' && window.matchMedia?.(MEDIA_QUERY).matches ? 'dark' : 'light'
}

function savedTheme(): ThemeState | null {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? 'null') as Partial<ThemeState> | null
    if (saved?.mode !== 'light' && saved?.mode !== 'dark') return null
    const accent = ACCENTS.find(({ key }) => key === saved.accent)?.key ?? 'aurora'
    return { mode: saved.mode, accent }
  } catch { return null }
}

export function readTheme(): ThemeState {
  return savedTheme() ?? { mode: systemMode(), accent: 'aurora' }
}

export function applyTheme(state: ThemeState): void {
  const root = document.documentElement
  root.dataset.theme = state.mode
  root.dataset.accent = state.accent
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', state.mode === 'dark' ? '#1a221e' : '#f6f4ee')
}

const state = ref(readTheme())
const followingSystem = ref(!savedTheme())
let listening = false

export function bootTheme(): void {
  applyTheme(state.value)
  if (listening) return
  listening = true
  window.matchMedia?.(MEDIA_QUERY).addEventListener('change', () => {
    if (followingSystem.value) {
      state.value = { ...state.value, mode: systemMode() }
      applyTheme(state.value)
    }
  })
}

export function useTheme() {
  function commit(next: ThemeState) {
    state.value = next
    followingSystem.value = false
    applyTheme(next)
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(next)) } catch { /* preference stays in memory */ }
  }
  return {
    mode: computed(() => state.value.mode),
    accent: computed(() => state.value.accent),
    isDark: computed(() => state.value.mode === 'dark'),
    followsSystem: computed(() => followingSystem.value),
    setMode: (mode: ThemeMode) => commit({ ...state.value, mode }),
    setAccent: (accent: AccentKey) => commit({ ...state.value, accent }),
    toggleMode: () => commit({ ...state.value, mode: state.value.mode === 'dark' ? 'light' : 'dark' }),
    reset: () => {
      followingSystem.value = true
      try { localStorage.removeItem(STORAGE_KEY) } catch { /* preference stays in memory */ }
      state.value = { mode: systemMode(), accent: 'aurora' }
      applyTheme(state.value)
    },
  }
}

export function naivePalette(mode: ThemeMode, accent: AccentKey) {
  const primary = {
    aurora: { light: '#205540', dark: '#b5dba3' },
    sunset: { light: '#983b2f', dark: '#ffc2aa' },
    mint: { light: '#235b70', dark: '#a9dcdf' },
  }[accent][mode]
  return { primary, primaryHover: primary, primaryPressed: primary, primarySuppl: primary }
}

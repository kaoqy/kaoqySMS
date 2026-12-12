<template>
  <!-- 前台：只做明暗切换 -->
  <button
    v-if="variant === 'toggle'"
    type="button"
    class="trigger toggle"
    :aria-label="isDark ? '切换到明亮模式' : '切换到深空模式'"
    :title="isDark ? '切换到明亮模式' : '切换到深空模式'"
    @click="toggleMode"
  >
    <Icon :name="isDark ? 'sun' : 'moon'" :size="16" />
  </button>

  <!-- 后台：2×3 小面板（明/暗 + 3 个强调色） -->
  <div v-else ref="root" class="host">
    <button
      type="button"
      class="trigger panel-btn"
      aria-label="主题设置"
      :aria-expanded="open ? 'true' : 'false'"
      aria-haspopup="dialog"
      @click="open = !open"
    >
      <Icon name="palette" :size="16" />
      <span class="sr-only">主题设置</span>
    </button>

    <Transition name="pop">
      <div v-if="open" class="panel" role="dialog" aria-label="主题设置">
        <p class="cap">外观</p>
        <div class="grid">
          <button
            v-for="m in MODES"
            :key="m.key"
            type="button"
            class="cell mode"
            :class="{ on: mode === m.key }"
            :aria-pressed="mode === m.key ? 'true' : 'false'"
            :aria-label="`使用${m.label}外观`"
            @click="pickMode(m.key)"
          >
            <Icon :name="m.key === 'dark' ? 'moon' : 'sun'" :size="15" />
            <span>{{ m.label }}</span>
          </button>
          <button
            type="button"
            class="cell mode"
            :class="{ on: false }"
            aria-label="恢复跟随系统"
            @click="reset"
          >
            <Icon name="refresh" :size="15" />
            <span>跟随系统</span>
          </button>
        </div>

        <p class="cap">强调色</p>
        <div class="grid">
          <button
            v-for="a in ACCENTS"
            :key="a.key"
            type="button"
            class="cell accent"
            :class="{ on: accent === a.key }"
            :aria-pressed="accent === a.key ? 'true' : 'false'"
            :aria-label="`强调色：${a.label}`"
            :title="a.label"
            @click="pickAccent(a.key)"
          >
            <span class="swatch" :style="{ background: a.swatch }" aria-hidden="true" />
            <span class="aname">{{ a.label }}</span>
          </button>
        </div>
      </div>
    </Transition>
  </div>
</template>

<script setup lang="ts">
import { onUnmounted, ref, watch } from 'vue'
import Icon from './Icon.vue'
import { ACCENTS, MODES, useTheme, type AccentKey, type ThemeMode } from '@/theme'

withDefaults(defineProps<{ variant?: 'panel' | 'toggle' }>(), { variant: 'panel' })

const { mode, accent, isDark, setMode, setAccent, toggleMode, reset } = useTheme()

const open = ref(false)
const root = ref<HTMLElement | null>(null)

function pickMode(m: ThemeMode) {
  setMode(m)
}

function pickAccent(a: AccentKey) {
  setAccent(a)
}

function onDocDown(e: MouseEvent) {
  const el = root.value
  if (!el) return
  if (e.target instanceof Node && !el.contains(e.target)) open.value = false
}

function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape') open.value = false
}

watch(open, (v) => {
  if (typeof document === 'undefined') return
  if (v) {
    document.addEventListener('mousedown', onDocDown)
    document.addEventListener('keydown', onKey)
  } else {
    document.removeEventListener('mousedown', onDocDown)
    document.removeEventListener('keydown', onKey)
  }
})

onUnmounted(() => {
  if (typeof document === 'undefined') return
  document.removeEventListener('mousedown', onDocDown)
  document.removeEventListener('keydown', onKey)
})
</script>

<style scoped>
.host {
  position: relative;
  display: flex;
}

.trigger {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  flex: none;
  padding: 0;
  border-radius: 50%;
  border: 1px solid var(--line);
  background: var(--glass-bg-2);
  color: var(--ink-2);
  cursor: pointer;
  transition:
    color var(--t),
    border-color var(--t),
    background var(--t),
    box-shadow var(--t);
}

.trigger:hover {
  color: var(--acc);
  border-color: var(--acc-line);
  background: var(--acc-soft-2);
}

.trigger[aria-expanded='true'] {
  color: var(--acc);
  border-color: var(--acc-line);
  box-shadow: var(--sh-glow);
}

.toggle {
  width: 34px;
  height: 34px;
}

.panel {
  position: absolute;
  bottom: calc(100% + 10px);
  left: 0;
  z-index: var(--z-tooltip);
  width: 236px;
  padding: 12px;
  border-radius: var(--r-lg);
  border: 1px solid var(--line-strong);
  background: var(--surface);
  box-shadow: var(--sh-2);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.cap {
  font-size: var(--fs-10);
  font-weight: var(--fw-semibold);
  letter-spacing: var(--ls-caps);
  text-transform: uppercase;
  color: var(--ink-3);
}

/* 2 行 × 3 列 */
.grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 6px;
}

.cell {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  height: 46px;
  padding: 0 4px;
  border-radius: var(--r-sm);
  border: 1px solid var(--line);
  background: var(--glass-bg-2);
  color: var(--ink-2);
  font-family: inherit;
  font-size: var(--fs-10);
  font-weight: var(--fw-semibold);
  cursor: pointer;
  transition:
    color var(--t),
    border-color var(--t),
    background var(--t);
}

.cell:hover {
  color: var(--ink-1);
  border-color: var(--line-strong);
}

.cell.on {
  color: var(--acc);
  border-color: var(--acc-line);
  background: var(--acc-soft);
}

.accent {
  height: 40px;
}

.swatch {
  width: 15px;
  height: 15px;
  border-radius: 50%;
  box-shadow: 0 0 0 1px var(--line-strong);
}

.accent.on .swatch {
  box-shadow:
    0 0 0 1px var(--acc-line),
    0 0 10px -1px var(--acc-1);
}

.aname {
  font-size: var(--fs-10);
  color: inherit;
}

.pop-enter-active,
.pop-leave-active {
  transition:
    opacity var(--dur-2) var(--ease-out),
    transform var(--dur-2) var(--ease-out);
}

.pop-enter-from,
.pop-leave-to {
  opacity: 0;
  transform: translateY(6px) scale(0.98);
}
</style>

<template>
  <button
    v-if="variant === 'toggle'"
    type="button" class="btn btn-outline btn-icon theme-toggle"
    :aria-label="isDark ? '切换到明亮模式' : '切换到深色模式'"
    :title="isDark ? '切换到明亮模式' : '切换到深色模式'"
    @click="toggleMode"
  >
    <Icon :name="isDark ? 'sun' : 'moon'" :size="17" />
  </button>
  <div v-else ref="host" class="theme-host" @keydown.esc.stop="close(true)">
    <button
      ref="trigger" type="button" class="btn btn-outline btn-icon theme-toggle"
      aria-label="外观设置" title="外观设置" :aria-expanded="open" @click="open = !open"
    >
      <Icon name="palette" :size="18" />
    </button>
    <div v-if="open" class="theme-popover" role="group" aria-label="外观设置">
      <span class="eyebrow">外观</span>
      <div class="choices">
        <button v-for="m in MODES" :key="m.key" type="button" class="btn btn-outline btn-sm"
          :aria-pressed="!followsSystem && mode === m.key" @click="setMode(m.key)">{{ m.label }}</button>
        <button type="button" class="btn btn-outline btn-sm" :aria-pressed="followsSystem" @click="reset">随系统</button>
      </div>
      <span class="eyebrow">强调色</span>
      <div class="choices">
        <button v-for="a in ACCENTS" :key="a.key" type="button" class="btn btn-outline btn-sm"
          :aria-pressed="accent === a.key" @click="setAccent(a.key)">
          <span class="swatch" :style="{ background: a.swatch }" aria-hidden="true" />{{ a.label }}
        </button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import Icon from './Icon.vue'
import { ACCENTS, MODES, useTheme } from '@/theme'

withDefaults(defineProps<{ variant?: 'panel' | 'toggle' }>(), { variant: 'panel' })
const { mode, accent, isDark, followsSystem, setMode, setAccent, toggleMode, reset } = useTheme()
const open = ref(false)
const host = ref<HTMLElement | null>(null)
const trigger = ref<HTMLButtonElement | null>(null)

function close(restore = false) {
  if (!open.value) return
  open.value = false
  if (restore) trigger.value?.focus()
}
function onOutside(event: Event) {
  if (event.target instanceof Node && !host.value?.contains(event.target)) close()
}
onMounted(() => {
  if (!host.value) return
  document.addEventListener('pointerdown', onOutside)
  document.addEventListener('focusin', onOutside)
})
onUnmounted(() => {
  document.removeEventListener('pointerdown', onOutside)
  document.removeEventListener('focusin', onOutside)
})
</script>

<style scoped>
.theme-host { position: relative; }
.theme-toggle { color: var(--ink-2); }
.theme-popover {
  position: absolute; top: calc(100% + 10px); right: 0; z-index: var(--z-overlay);
  display: grid; gap: 8px; width: min(246px, calc(100vw - 40px)); padding: 13px;
  background: var(--surface); border: 1px solid var(--line-strong); border-radius: var(--r-lg); box-shadow: var(--sh-2);
}
.choices { display: grid; gap: 5px; grid-template-columns: repeat(3, minmax(0, 1fr)); }
.choices + .eyebrow { margin-top: 4px; }
.choices .btn { padding-inline: 4px; gap: 4px; }
.btn[aria-pressed='true'] { color: var(--acc); background: var(--acc-soft); border-color: var(--acc); }
.swatch { width: 8px; height: 8px; border-radius: 50%; flex: none; }
</style>

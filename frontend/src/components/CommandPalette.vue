<template>
  <dialog
    v-if="open"
    ref="dialogEl"
    class="modal palette"
    aria-label="快速导航"
    @cancel.prevent="close"
    @click.self="close"
  >
    <div class="palette-search">
      <Icon name="search" :size="18" />
      <input
        ref="inputEl"
        v-model="query"
        type="text"
        role="combobox"
        aria-expanded="true"
        aria-controls="palette-list"
        :aria-activedescendant="filtered.length ? `palette-item-${active}` : undefined"
        aria-label="搜索页面"
        placeholder="搜索页面…（↑↓ 选择，Enter 打开）"
        autocomplete="off"
        spellcheck="false"
        @keydown.down.prevent="move(1)"
        @keydown.up.prevent="move(-1)"
        @keydown.enter.prevent="choose(active)"
        @keydown.esc.prevent="close"
      />
      <kbd aria-hidden="true">ESC</kbd>
    </div>
    <ul id="palette-list" class="palette-list" role="listbox" aria-label="页面">
      <li
        v-for="(item, i) in filtered"
        :id="`palette-item-${i}`"
        :key="item.to"
        role="option"
        :aria-selected="i === active"
        class="palette-item"
        :class="{ active: i === active, current: item.to === currentPath }"
        @mouseenter="active = i"
        @click="choose(i)"
      >
        <Icon :name="item.icon" :size="17" />
        <span class="palette-label">{{ item.label }}</span>
        <span class="palette-section mono">{{ item.section }}</span>
        <span v-if="item.to === currentPath" class="pill brand">当前</span>
      </li>
      <li v-if="!filtered.length" class="palette-empty" role="option" aria-selected="false">
        没有匹配的页面，换个关键词试试。
      </li>
    </ul>
    <p class="palette-foot faint">Ctrl / ⌘ + K 随时打开 · 共 {{ items.length }} 个页面</p>
  </dialog>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Icon from './Icon.vue'
import type { IconName } from './icons'

export interface PaletteItem {
  to: string
  label: string
  icon: IconName
  section: string
  keywords?: string
}

const props = defineProps<{ items: readonly PaletteItem[] }>()
const open = defineModel<boolean>({ default: false })

const route = useRoute()
const router = useRouter()
const query = ref('')
const active = ref(0)
const dialogEl = ref<HTMLDialogElement | null>(null)
const inputEl = ref<HTMLInputElement | null>(null)
let returnFocus: HTMLElement | null = null

const currentPath = computed(() => route.path)
const filtered = computed(() => {
  const q = query.value.trim().toLowerCase()
  if (!q) return [...props.items]
  return props.items.filter((item) =>
    `${item.label} ${item.section} ${item.keywords ?? ''} ${item.to}`.toLowerCase().includes(q),
  )
})

watch(query, () => { active.value = 0 })
watch(open, async (value) => {
  if (value) {
    returnFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null
    query.value = ''
    active.value = Math.max(0, props.items.findIndex((i) => i.to === route.path))
    await nextTick()
    dialogEl.value?.showModal()
    inputEl.value?.focus()
  } else {
    returnFocus?.focus?.()
    returnFocus = null
  }
})

function move(delta: number): void {
  if (!filtered.value.length) return
  active.value = (active.value + delta + filtered.value.length) % filtered.value.length
  document.getElementById(`palette-item-${active.value}`)?.scrollIntoView({ block: 'nearest' })
}

function choose(index: number): void {
  const item = filtered.value[index]
  if (!item) return
  close()
  if (item.to !== route.path) void router.push(item.to)
}

function close(): void {
  open.value = false
}

function onGlobalKey(event: KeyboardEvent): void {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault()
    open.value = !open.value
  }
}

onMounted(() => window.addEventListener('keydown', onGlobalKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onGlobalKey))
</script>

<style scoped>
.palette {
  width: min(560px, calc(100vw - 24px));
  margin-top: min(12dvh, 110px);
  padding: 0;
  overflow: hidden;
}
.palette::backdrop { background: var(--overlay); }
.palette-search {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 6px 14px;
  border-bottom: 1px solid var(--line);
  color: var(--ink-3);
}
.palette-search input {
  flex: 1;
  min-width: 0;
  min-height: 48px;
  border: 0;
  background: transparent;
  color: var(--ink-1);
  font-size: var(--fs-15);
}
.palette-search input:focus-visible { outline: none; }
.palette-search kbd {
  padding: 2px 6px;
  border: 1px solid var(--line-strong);
  border-bottom-width: 2px;
  border-radius: var(--r-xs);
  font: var(--fs-10) var(--font-mono);
  color: var(--ink-3);
}
.palette-list { max-height: min(52dvh, 420px); overflow: auto; padding: 6px; }
.palette-item {
  display: flex;
  align-items: center;
  gap: 11px;
  min-height: var(--touch);
  padding: 7px 11px;
  border-radius: var(--r-sm);
  color: var(--ink-2);
  cursor: pointer;
}
.palette-item.active { background: var(--acc-soft); color: var(--ink-1); }
.palette-label { flex: 1; min-width: 0; font-size: var(--fs-14); font-weight: var(--fw-medium); }
.palette-section { color: var(--ink-3); font-size: var(--fs-10); letter-spacing: var(--ls-caps); }
.palette-empty { padding: 22px 14px; color: var(--ink-3); font-size: var(--fs-13); text-align: center; }
.palette-foot { padding: 9px 14px; border-top: 1px solid var(--line); font-size: var(--fs-11); }
@media (pointer: coarse) {
  .palette-search input { font-size: 16px; }
}
</style>

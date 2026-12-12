<template>
  <RouterLink :to="to" class="brand" aria-label="kaoqySMS 首页">
    <span class="mark" aria-hidden="true">
      <span class="halo" />
      <span class="core" />
    </span>
    <span class="txt">
      <strong>kaoqySMS</strong>
      <span v-if="sub" class="sub">{{ sub }}</span>
    </span>
  </RouterLink>
</template>

<script setup lang="ts">
withDefaults(defineProps<{ to?: string; sub?: string }>(), { to: '/', sub: '' })
</script>

<style scoped>
.brand {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
  border-radius: var(--r-sm);
}

/* 品牌标记 = 极光本身：一枚发光的小行星，外圈轨道环 */
.mark {
  position: relative;
  width: 30px;
  height: 30px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: 50%;
  background: var(--acc-soft);
  border: 1px solid var(--acc-line);
}

.halo {
  position: absolute;
  inset: -1px;
  border-radius: 50%;
  border: 1px solid var(--acc-line);
  opacity: 0.5;
  transform: rotate(-24deg) scaleY(0.62);
}

.core {
  width: 11px;
  height: 11px;
  border-radius: 50%;
  background: var(--grad);
  box-shadow: 0 0 12px -1px var(--acc-1);
}

.txt {
  display: flex;
  flex-direction: column;
  line-height: 1.1;
  min-width: 0;
}

strong {
  font-size: var(--fs-14);
  font-weight: var(--fw-bold);
  letter-spacing: var(--ls-tight);
  color: var(--ink-1);
}

.sub {
  font-size: var(--fs-10);
  color: var(--ink-3);
  letter-spacing: var(--ls-wide);
  text-transform: uppercase;
}
</style>

<template>
  <RouterLink :to="to" class="brand" aria-label="kaoqySMS">
    <span class="mark" aria-hidden="true">
      <Icon name="zap" :size="15" />
    </span>
    <span class="txt">
      <strong>kaoqySMS</strong>
      <span v-if="sub" class="sub">{{ sub }}</span>
    </span>
  </RouterLink>
</template>

<script setup lang="ts">
import Icon from './Icon.vue'

withDefaults(defineProps<{ to?: string; sub?: string }>(), { to: '/', sub: '' })
</script>

<style scoped>
.brand {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.mark {
  width: 30px;
  height: 30px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: 9px;
  background: var(--grad);
  color: #fff;
  box-shadow: 0 8px 20px -12px rgba(79, 70, 229, 1);
}

.txt {
  display: flex;
  flex-direction: column;
  line-height: 1.1;
  min-width: 0;
}

strong {
  font-size: 14.5px;
  font-weight: 700;
  letter-spacing: -0.01em;
}

.sub {
  font-size: 10.5px;
  color: var(--text-faint);
  letter-spacing: 0.04em;
}
</style>

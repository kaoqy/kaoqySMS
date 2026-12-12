<template>
  <section class="settings-section" :id="sectionId" :aria-labelledby="`${sectionId}-title`">
    <header class="section-intro">
      <p class="eyebrow">{{ index }}</p>
      <h2 :id="`${sectionId}-title`" class="section-title">{{ title }}</h2>
      <p v-if="description" class="faint">{{ description }}</p>
    </header>
    <div class="section-body"><slot /></div>
  </section>
</template>

<script setup lang="ts">
defineProps<{ sectionId: string; index: string; title: string; description?: string }>()
</script>

<style scoped>
.settings-section {
  display: grid;
  grid-template-columns: minmax(0, .85fr) minmax(0, 2fr);
  align-items: start;
  padding: clamp(14px, 3vw, 26px);
  gap: 14px clamp(18px, 3vw, 32px);
  min-width: 0;
  scroll-margin-top: 130px;
}
.section-intro h2 { margin: 3px 0 5px; }
.section-intro .faint { font-size: var(--fs-13, 13px); }
.section-body { display: grid; gap: 12px; min-width: 0; }
@container (max-width: 585px) {
  .settings-section { grid-template-columns: minmax(0, 1fr); }
}
</style>

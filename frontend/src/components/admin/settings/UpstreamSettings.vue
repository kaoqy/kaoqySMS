<template>
  <DeskSettingsSection section-id="settings-upstream" index="07 / UPSTREAM" title="上游参数" description="现有的套餐、默认支付方式与请求限制。">
    <div class="form-grid">
      <div class="settings-field"><span>$1 试用套餐 ID</span><AppInput v-model="form.kitesim_trial_package_id" mono placeholder="1958014808238002177" ariaLabel="试用套餐 ID" /></div>
      <div class="settings-field"><span>备用套餐 ID</span><AppInput v-model="form.kitesim_fallback_package_id" mono placeholder="1958014854161436673" ariaLabel="备用套餐 ID" /></div>
      <div class="settings-field form-wide"><span>默认支付方式</span><AppSelect v-model="form.kitesim_pay_method_id" :options="payMethodOptions" ariaLabel="默认支付方式" /></div>
      <div class="settings-field"><span>最小请求间隔</span><AppNumber v-model="form.kitesim_min_interval_ms" :min="0" :max="5000" suffix="ms" ariaLabel="最小请求间隔（毫秒）" /></div>
      <div class="settings-field"><span>最大并发</span><AppNumber v-model="form.kitesim_max_concurrency" :min="1" :max="8" ariaLabel="最大并发" /></div>
    </div>
  </DeskSettingsSection>
</template>

<script setup lang="ts">
import AppInput from '@/components/AppInput.vue'
import AppNumber from '@/components/AppNumber.vue'
import AppSelect from '@/components/AppSelect.vue'
import DeskSettingsSection from '@/components/admin/DeskSettingsSection.vue'
import { payMethodOptions, type SettingsForm } from '@/utils/settingsForm'

defineProps<{ form: SettingsForm }>()
</script>

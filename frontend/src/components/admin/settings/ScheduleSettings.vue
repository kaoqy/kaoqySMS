<template>
  <DeskSettingsSection section-id="settings-schedule" index="06 / SCHEDULER" title="轮询与保活" description="设置后台查询间隔、每日保活和前台访问限流。">
    <fieldset class="nested-fields">
      <legend>私有号码轮询（每个号码独立计时）</legend>
      <div class="form-grid">
        <div class="settings-field"><span>最短间隔</span><AppNumber v-model="form.sms_poll_min" :min="5" :max="600" suffix="秒" ariaLabel="私有号码最短轮询间隔（秒）" /></div>
        <div class="settings-field"><span>最长间隔</span><AppNumber v-model="form.sms_poll_max" :min="5" :max="900" suffix="秒" ariaLabel="私有号码最长轮询间隔（秒）" /></div>
      </div>
      <p class="faint hint">已启用的私有号码各自独立排期，每次随机 25–45 秒，不再区分峰谷时段；公开号码不进入队列。</p>
    </fieldset>
    <fieldset class="nested-fields">
      <legend>公开号码按需刷新</legend>
      <div class="form-grid">
        <div class="settings-field"><span>最小查询间隔</span><AppNumber v-model="form.public_refresh_interval" :min="30" :max="3600" suffix="秒" ariaLabel="公开号码最小查询间隔（秒）" /></div>
        <div class="settings-field"><span>订单轮询</span><AppNumber v-model="form.order_poll_interval" :min="10" :max="600" suffix="秒" ariaLabel="订单轮询间隔（秒）" /></div>
      </div>
      <p class="faint hint">访客请求只读缓存；距上次尝试超过该间隔且无在途查询时，后台线程才拉取一次并替换缓存，前台不会等待上游。最低 30 秒。</p>
    </fieldset>
    <div class="form-grid">
      <div class="settings-field"><span>前台限流</span><AppNumber v-model="form.public_rate_limit" :min="1" :max="60" suffix="次/分" ariaLabel="前台限流（次/分）" /></div>
    </div>
    <div class="switch-field"><span>启用每日保活</span><AppSwitch v-model="form.keepalive_enabled" ariaLabel="启用每日保活" /></div>
    <fieldset class="nested-fields">
      <legend>保活窗口 · UTC</legend>
      <div class="form-grid">
        <div class="settings-field"><span>开始时间</span><AppInput v-model="form.keepalive_window_start" mono placeholder="02:00" ariaLabel="保活开始时间（UTC）" /></div>
        <div class="settings-field"><span>结束时间</span><AppInput v-model="form.keepalive_window_end" mono placeholder="06:00" ariaLabel="保活结束时间（UTC）" /></div>
      </div>
      <p class="faint hint">按 24 小时制填写，例如 02:00 至 06:00。</p>
    </fieldset>
  </DeskSettingsSection>
</template>

<script setup lang="ts">
import AppInput from '@/components/AppInput.vue'
import AppNumber from '@/components/AppNumber.vue'
import AppSwitch from '@/components/AppSwitch.vue'
import DeskSettingsSection from '@/components/admin/DeskSettingsSection.vue'
import type { SettingsForm } from '@/utils/settingsForm'

defineProps<{ form: SettingsForm }>()
</script>

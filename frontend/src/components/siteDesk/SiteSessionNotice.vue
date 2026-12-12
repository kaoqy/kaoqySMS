<template>
  <EmptyState icon="lock" title="请重新验证站点登录" hint="当前无法验证你的站点会话。已隐藏私人内容。">
    <template #action><AppButton variant="primary" :loading="busy" @click="recover">重新验证登录</AppButton></template>
  </EmptyState>
</template>

<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import { useRouter } from 'vue-router'
import AppButton from '@/components/AppButton.vue'
import EmptyState from '@/components/EmptyState.vue'
import { useSiteAuthStore } from '@/stores/siteAuth'

const props = defineProps<{ next: '/me' | '/shop' }>()
const emit = defineEmits<{ recovered: [] }>()
const auth = useSiteAuthStore()
const router = useRouter()
const busy = ref(false)
let live = true
onBeforeUnmount(() => { live = false })

async function recover() {
  if (busy.value) return
  busy.value = true
  try {
    await auth.me()
    if (!live) return
    if (auth.username) emit('recovered')
    else await router.replace({ name: 'siteLogin', query: { next: props.next } })
  } finally { busy.value = false }
}
</script>

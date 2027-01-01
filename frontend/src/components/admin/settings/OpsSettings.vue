<template>
  <div class="settings-sheet">
    <DeskSettingsSection section-id="settings-ops" index="10 / OPS" title="运维与备份"
      description="系统自检与数据库在线备份，立即生效，不随上方设置一并保存。备份保存在数据目录的 backups 子目录，创建后自动保留最近 10 份。">
      <div class="ops-actions">
        <AppButton size="sm" variant="outline" :loading="loading" @click="load">
          <template #icon><Icon name="refresh" :size="14" /></template>刷新自检
        </AppButton>
        <AppButton size="sm" variant="primary" :loading="creating" @click="createBackup">
          <template #icon><Icon name="server" :size="14" /></template>创建备份
        </AppButton>
        <span v-if="selfcheck" class="pill" :class="statusClass(selfcheck.status)">
          <span class="dot" />整体{{ statusLabel(selfcheck.status) }}
        </span>
        <span v-if="selfcheck" class="faint ops-checked">检查于 {{ formatTime(selfcheck.checked_at) }}</span>
      </div>

      <DeskState v-if="loading && !selfcheck && !backups.length" kind="loading" icon="clock"
        title="正在运行系统自检…" />
      <DeskState v-else-if="loadError && !selfcheck && !backups.length" kind="error"
        title="无法读取运维信息" :hint="loadError">
        <template #action>
          <AppButton size="sm" variant="outline" @click="load">重试</AppButton>
        </template>
      </DeskState>
      <template v-else>
        <p v-if="loadError" class="notice bad" role="alert">{{ loadError }}</p>

        <ul v-if="selfcheck" class="ops-checks" role="list" aria-label="系统自检结果">
          <li v-for="item in selfcheck.items" :key="item.key" class="ops-check">
            <span class="pill" :class="statusClass(item.status)">
              <span class="dot" />{{ statusLabel(item.status) }}
            </span>
            <div class="ops-check-main">
              <strong>{{ item.label }}</strong>
              <span class="faint">{{ item.message }}</span>
            </div>
          </li>
        </ul>

        <div class="ops-backups-head">
          <strong>数据库备份</strong>
          <span class="faint">共 {{ backups.length }} 份</span>
        </div>
        <DeskState v-if="!backups.length" icon="server" title="尚无备份"
          hint="点击「创建备份」生成第一份在线备份（不中断服务）。" />
        <ul v-else class="ops-backups" role="list">
          <li v-for="backup in backups" :key="backup.name" class="ops-backup">
            <div class="ops-backup-main">
              <p class="ops-backup-title">
                <strong class="mono">{{ backup.name }}</strong>
                <span v-if="backup.integrity === 'ok'" class="pill ok"><span class="dot" />校验通过</span>
                <span v-else-if="backup.integrity" class="pill bad">校验异常</span>
                <span v-else class="pill mute">无清单</span>
                <span v-if="backup.instance_included" class="pill info">含实例密钥副本</span>
              </p>
              <p class="ops-backup-meta faint">
                <span>{{ formatTime(backup.created_at) }}</span>
                <span class="mono">{{ formatBytes(backup.size) }}</span>
                <span v-if="backup.app_version">v{{ backup.app_version }}</span>
                <span v-if="backup.sha256" class="mono" :title="backup.sha256">
                  sha256 {{ backup.sha256.slice(0, 12) }}…
                </span>
              </p>
            </div>
            <div class="ops-backup-actions">
              <AppButton size="sm" variant="outline" :loading="downloading === backup.name"
                @click="downloadBackup(backup)">下载</AppButton>
              <AppButton size="sm" variant="ghost" :loading="deleting === backup.name"
                @click="deleteBackup(backup)">删除</AppButton>
            </div>
          </li>
        </ul>

        <p class="notice info ops-restore">
          恢复不在后台在线执行，避免覆盖正在使用的数据库。需要恢复时：先下载目标备份，
          停止服务后在服务器部署目录按 <span class="mono">restore.sh</span> 的说明执行恢复，
          完成后再启动服务。后台创建的备份会自动附带实例密钥副本（<span class="mono">.instance.json</span>），
          恢复时与数据库成对还原；只下载 .db 异地保存时请另行妥善保管实例密钥，
          丢失会导致备份里的加密字段无法解密。
        </p>
      </template>
    </DeskSettingsSection>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { confirmDialog, useMessage } from '@/feedback'
import AppButton from '@/components/AppButton.vue'
import Icon from '@/components/Icon.vue'
import DeskSettingsSection from '@/components/admin/DeskSettingsSection.vue'
import DeskState from '@/components/admin/DeskState.vue'
import { apiDelete, apiGet, apiPost, ApiError } from '@/api/client'

type OpsStatus = 'ok' | 'warn' | 'error'

interface SelfcheckItem {
  key: string
  label: string
  status: OpsStatus
  message: string
  value: unknown
}

interface Selfcheck {
  status: OpsStatus
  app_version: string
  python_version: string
  uptime_seconds: number
  started_at: string
  checked_at: string
  items: SelfcheckItem[]
}

interface Backup {
  name: string
  size: number
  created_at: string
  modified_at: string
  app_version: string | null
  sha256: string | null
  integrity: string | null
  instance_included: boolean
  manifest: Record<string, unknown> | null
}

const message = useMessage()
const selfcheck = ref<Selfcheck | null>(null)
const backups = ref<Backup[]>([])
const loading = ref(false)
const loadError = ref('')
const creating = ref(false)
const downloading = ref<string | null>(null)
const deleting = ref<string | null>(null)

function statusLabel(status: OpsStatus): string {
  return status === 'ok' ? '正常' : status === 'warn' ? '注意' : '异常'
}

function statusClass(status: OpsStatus): string {
  return status === 'ok' ? 'ok' : status === 'warn' ? 'warn' : 'bad'
}

function formatBytes(size: number): string {
  if (!Number.isFinite(size) || size < 0) return '—'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let value = size
  let unit = 0
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024
    unit += 1
  }
  return unit === 0 ? `${value} ${units[unit]}` : `${value.toFixed(1)} ${units[unit]}`
}

const timeFormatter = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit',
  hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false,
})

function formatTime(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : timeFormatter.format(date)
}

async function load() {
  if (loading.value) return
  loading.value = true
  loadError.value = ''
  const [check, list] = await Promise.allSettled([
    apiGet<Selfcheck>('/admin/ops/selfcheck'),
    apiGet<{ items: Backup[]; total: number }>('/admin/ops/backups'),
  ])
  if (check.status === 'fulfilled') selfcheck.value = check.value
  if (list.status === 'fulfilled') backups.value = list.value.items
  const failed = [check, list].find((r) => r.status === 'rejected')
  if (failed && failed.status === 'rejected') {
    loadError.value = failed.reason instanceof ApiError
      ? failed.reason.message : '读取运维信息失败'
  }
  loading.value = false
}

async function createBackup() {
  if (creating.value) return
  creating.value = true
  try {
    const result = await apiPost<{ backup: Backup; pruned: string[] }>(
      '/admin/ops/backups', { keep: 10 })
    message.success(result.pruned.length
      ? `备份已创建（${result.backup.name}），已修剪 ${result.pruned.length} 份旧备份`
      : `备份已创建（${result.backup.name}）`)
    await load()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '创建备份失败')
  } finally {
    creating.value = false
  }
}

async function downloadBackup(backup: Backup) {
  if (downloading.value) return
  downloading.value = backup.name
  try {
    const resp = await fetch(
      `/api/admin/ops/backups/${encodeURIComponent(backup.name)}/download`,
      { credentials: 'include', headers: { 'X-Requested-With': 'fetch' } })
    if (!resp.ok) {
      const payload = await resp.json().catch(() => null) as
        { error?: { message?: string } } | null
      throw new Error(payload?.error?.message || `下载失败（HTTP ${resp.status}）`)
    }
    const url = URL.createObjectURL(await resp.blob())
    const link = document.createElement('a')
    link.href = url
    link.download = backup.name
    document.body.appendChild(link)
    link.click()
    link.remove()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  } catch (err) {
    message.error(err instanceof Error ? err.message : '下载备份失败')
  } finally {
    downloading.value = null
  }
}

async function deleteBackup(backup: Backup) {
  if (deleting.value) return
  const confirmed = await confirmDialog({
    title: `删除备份 ${backup.name}？`,
    content: '备份文件与清单将一并删除且无法恢复。如需保留，请先下载到本地。',
    positiveText: '删除备份',
    negativeText: '取消',
  })
  if (!confirmed) return
  deleting.value = backup.name
  try {
    await apiDelete(`/admin/ops/backups/${encodeURIComponent(backup.name)}`)
    message.success(`已删除备份 ${backup.name}`)
    await load()
  } catch (err) {
    message.error(err instanceof ApiError ? err.message : '删除备份失败')
  } finally {
    deleting.value = null
  }
}

onMounted(() => { void load() })
</script>

<style scoped>
.ops-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 7px 10px; }
.ops-checked { font-size: var(--fs-12, 12px); }
.ops-checks, .ops-backups { display: grid; margin: 0; padding: 0; list-style: none; }
.ops-check {
  display: flex; align-items: flex-start; gap: 10px;
  padding-block: 8px; min-width: 0; overflow-wrap: anywhere;
}
.ops-check + .ops-check { border-top: 1px solid var(--line); }
.ops-check .pill { flex: none; margin-top: 1px; }
.ops-check-main { display: grid; gap: 2px; min-width: 0; font-size: var(--fs-13, 13px); }
.ops-backups-head {
  display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 9px;
  margin-top: 6px; font-size: var(--fs-13, 13px);
}
.ops-backup {
  display: flex; flex-wrap: wrap; align-items: flex-start; justify-content: space-between;
  gap: 8px 16px; padding-block: 11px; min-width: 0; overflow-wrap: anywhere;
}
.ops-backup + .ops-backup { border-top: 1px solid var(--line); }
.ops-backup-main { display: grid; gap: 5px; flex: 1 1 280px; min-width: 0; }
.ops-backup-title { display: flex; flex-wrap: wrap; align-items: center; gap: 5px 9px; margin: 0; }
.ops-backup-meta {
  display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; margin: 0;
  font-size: var(--fs-12, 12px);
}
.ops-backup-actions { display: flex; align-items: center; gap: 7px; flex: none; }
.ops-restore { font-size: var(--fs-13, 13px); }
</style>

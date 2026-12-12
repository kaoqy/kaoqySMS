# kaoqySMS 一键更新（Windows / PowerShell）
#   irm https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/update.ps1 | iex
$ErrorActionPreference = "Stop"

$Dir   = if ($env:KAOQYSMS_DIR)   { $env:KAOQYSMS_DIR }   else { Join-Path $HOME "kaoqysms" }
$Tag   = if ($env:KAOQYSMS_TAG)   { $env:KAOQYSMS_TAG }   else { "latest" }
$Image = if ($env:KAOQYSMS_IMAGE) { $env:KAOQYSMS_IMAGE } else { "ghcr.io/kaoqy/kaoqysms:$Tag" }

function Say($m)  { Write-Host $m -ForegroundColor Cyan }
function Warn($m) { Write-Host $m -ForegroundColor Yellow }

if (-not (Test-Path $Dir)) { throw "找不到安装目录 $Dir，请先跑 install.ps1" }
Set-Location $Dir
if (-not (Test-Path "docker-compose.yml")) { throw "$Dir 下没有 docker-compose.yml" }

if (Test-Path "data\kaoqysms.db") {
    New-Item -ItemType Directory -Force -Path "data\backups" | Out-Null
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    Copy-Item "data\kaoqysms.db" "data\backups\kaoqysms-$stamp.db"
    Say "→ 已备份数据库：data\backups\kaoqysms-$stamp.db"
    Get-ChildItem "data\backups\*.db" | Sort-Object LastWriteTime -Descending |
        Select-Object -Skip 5 | Remove-Item -Force -ErrorAction SilentlyContinue
}

(Get-Content docker-compose.yml -Raw) -replace 'image:\s*ghcr\.io/kaoqy/kaoqysms:\S+', "image: $Image" |
    Set-Content docker-compose.yml -Encoding utf8
Say "→ 目标镜像：$Image"

if ($env:KAOQYSMS_GHCR_TOKEN) {
    $u = if ($env:KAOQYSMS_GHCR_USER) { $env:KAOQYSMS_GHCR_USER } else { "kaoqy" }
    $env:KAOQYSMS_GHCR_TOKEN | docker login ghcr.io -u $u --password-stdin
}

Say "→ 拉取镜像"
docker compose pull
Say "→ 重启容器"
docker compose up -d

for ($i = 0; $i -lt 60; $i++) {
    try {
        Invoke-WebRequest "http://127.0.0.1:8000/api/public/health" -UseBasicParsing -TimeoutSec 3 *> $null
        Say "✅ 更新完成，服务已就绪"
        exit 0
    } catch { Start-Sleep -Seconds 2 }
}
Warn "健康检查未通过，用 docker compose logs -f 查看日志；备份在 $Dir\data\backups"
exit 1

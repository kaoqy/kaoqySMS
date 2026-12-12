# kaoqySMS 一键安装（Windows / PowerShell）
#   irm https://raw.githubusercontent.com/kaoqy/kaoqySMS/main/install.ps1 | iex
# 可选环境变量：KAOQYSMS_DIR / KAOQYSMS_PORT / KAOQYSMS_TAG / KAOQYSMS_IMAGE
$ErrorActionPreference = "Stop"

$Dir   = if ($env:KAOQYSMS_DIR)   { $env:KAOQYSMS_DIR }   else { Join-Path $HOME "kaoqysms" }
$Port  = if ($env:KAOQYSMS_PORT)  { $env:KAOQYSMS_PORT }  else { "8000" }
$Tag   = if ($env:KAOQYSMS_TAG)   { $env:KAOQYSMS_TAG }   else { "latest" }
$Image = if ($env:KAOQYSMS_IMAGE) { $env:KAOQYSMS_IMAGE } else { "ghcr.io/kaoqy/kaoqysms:$Tag" }

function Say($m)  { Write-Host $m -ForegroundColor Cyan }
function Warn($m) { Write-Host $m -ForegroundColor Yellow }

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "没有找到 docker，请先安装 Docker Desktop"
}
docker compose version *> $null
if ($LASTEXITCODE -ne 0) { throw "需要 docker compose v2（请升级 Docker Desktop）" }

Say "→ 安装目录：$Dir"
New-Item -ItemType Directory -Force -Path (Join-Path $Dir "data") | Out-Null
Set-Location $Dir

@"
services:
  kaoqysms:
    image: $Image
    container_name: kaoqysms
    restart: unless-stopped
    ports:
      - "$($Port):8000"
    environment:
      TZ: Asia/Shanghai
      DATA_DIR: /data
    volumes:
      - ./data:/data
"@ | Set-Content -Encoding utf8 docker-compose.yml

if ($env:KAOQYSMS_GHCR_TOKEN) {
    Say "→ 登录 ghcr.io（使用 KAOQYSMS_GHCR_TOKEN）"
    $env:KAOQYSMS_GHCR_TOKEN | docker login ghcr.io -u $(if ($env:KAOQYSMS_GHCR_USER) { $env:KAOQYSMS_GHCR_USER } else { "kaoqy" }) --password-stdin
}

Say "→ 拉取镜像 $Image"
docker compose pull
Say "→ 启动容器"
docker compose up -d

Say "→ 等待服务就绪"
$ready = $false
for ($i = 0; $i -lt 60; $i++) {
    try {
        Invoke-WebRequest "http://127.0.0.1:$Port/api/public/health" -UseBasicParsing -TimeoutSec 3 *> $null
        $ready = $true; break
    } catch { Start-Sleep -Seconds 2 }
}
if (-not $ready) { Warn "健康检查还没通过，用 docker compose logs -f 看日志" }

Write-Host ""
Say "  ✅ kaoqySMS 已启动：http://127.0.0.1:$Port"
Write-Host "  ⚠️  第一次打开会进入初始化向导 /setup：设置管理员账号 + temp-mail 接口"
Write-Host "     其余配置都在后台「设置」页里改，不需要 env、不需要重启。"
Write-Host "  数据目录：$Dir\data"
Write-Host ""

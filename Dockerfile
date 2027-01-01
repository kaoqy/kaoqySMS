# ---------- 前端构建 ----------
FROM node:22-alpine AS fe
WORKDIR /fe
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---------- Python 依赖构建（venv 整包拷贝到运行镜像）----------
FROM python:3.12-slim AS py-builder
ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
COPY requirements.txt ./
RUN /opt/venv/bin/pip install --no-cache-dir -r requirements.txt

# ---------- 运行 ----------
# 无 apt 安装（已移除 curl，健康检查改 python urllib）；进程以 uid 10001 运行。
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai \
    FORWARDED_ALLOW_IPS="" \
    PATH="/opt/venv/bin:$PATH"

# 非 root 用户。/data 是宿主 bind mount，属主通常是宿主用户而非 10001，
# 因此不设 USER：entrypoint 以 root 启动、先把 /data 内非 10001 属主的文件
# chown 给 10001、再降权 exec 主进程，现有安装升级无需手动 chown。
# 若在 compose 里显式 user: "10001:10001"，entrypoint 跳过 chown 直接 exec，
# 此时须先在宿主 chown -R 10001:10001 ./data。
RUN groupadd -g 10001 app \
 && useradd -u 10001 -g app -d /app -s /usr/sbin/nologin app \
 && mkdir -p /data \
 && chown 10001:10001 /data

COPY --from=py-builder /opt/venv /opt/venv

WORKDIR /app
# backend/ 含 data/model.npz（OCR 模型），勿在 .dockerignore 中排除 backend/data
COPY --chown=10001:10001 backend/ ./backend/
COPY --from=fe --chown=10001:10001 /fe/dist ./backend/app/static/

# entrypoint：root 时修正 /data 属主后降权到 10001；非 root 时直接 exec。
# 用 python 实现，避免依赖 gosu/setpriv 等额外包。
RUN printf '%s\n' \
      '#!/usr/local/bin/python3' \
      'import os, sys' \
      'UID = GID = 10001' \
      'if os.geteuid() == 0:' \
      '    for root, dirs, files in os.walk("/data"):' \
      '        for name in [root] + [os.path.join(root, n) for n in dirs + files]:' \
      '            try:' \
      '                st = os.lstat(name)' \
      '                if st.st_uid != UID or st.st_gid != GID:' \
      '                    os.lchown(name, UID, GID)' \
      '            except OSError:' \
      '                pass' \
      '    os.setgroups([])' \
      '    os.setgid(GID)' \
      '    os.setuid(UID)' \
      'os.execvp(sys.argv[1], sys.argv[1:])' \
      > /usr/local/bin/entrypoint.py \
 && chmod 755 /usr/local/bin/entrypoint.py

VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/public/health', timeout=3)" || exit 1

ENTRYPOINT ["/usr/local/bin/entrypoint.py"]
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers"]

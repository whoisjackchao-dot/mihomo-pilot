# 目标主机：iStoreOS / x86_64，Docker 27，/overlay 可用空间有限。
# 因此用 alpine 基础镜像 + 无缓存安装，并把构建产物控制在 ~120MB 以内（验收门槛 G6）。
FROM python:3.12-alpine

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MIHOMO_PILOT_CONFIG=/app/config.yaml

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY src/mihomo_pilot ./mihomo_pilot

# 非 root 运行：容器只需要读配置 + 出站访问控制器与代理端口。
RUN adduser -D -H -u 10001 pilot && chown -R pilot:pilot /app
USER pilot

EXPOSE 8787

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8787/healthz', timeout=3).status == 200 else 1)"

CMD ["python", "-m", "mihomo_pilot"]

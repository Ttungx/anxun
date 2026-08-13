FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple/ \
    PIP_TRUSTED_HOST=pypi.tuna.tsinghua.edu.cn \
    PIP_DEFAULT_TIMEOUT=120 \
    PIP_RETRIES=10 \
    PYTHONPATH=/app

WORKDIR /app

RUN rm -f /etc/apt/sources.list.d/debian.sources \
    && printf 'deb https://deb.debian.org/debian trixie main\n' > /etc/apt/sources.list \
    && printf 'deb https://deb.debian.org/debian trixie-updates main\n' >> /etc/apt/sources.list \
    && printf 'deb https://deb.debian.org/debian-security trixie-security main\n' >> /etc/apt/sources.list \
    && printf 'Acquire::Retries "5";\nAcquire::https::Timeout "30";\nAcquire::ForceIPv4 "true";\n' > /etc/apt/apt.conf.d/80-retries \
    && for i in 1 2 3 4 5; do apt-get update && break || sleep 5; done \
    && for i in 1 2 3 4 5; do apt-get install -y --no-install-recommends --fix-missing gcc g++ && break || (apt-get clean && sleep 5); done \
    && rm -rf /var/lib/apt/lists/*

COPY services/central-edge-seqcls-service/requirements.txt ./requirements.txt
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install --prefer-binary -r requirements.txt

COPY tanwei_traffic/ ./tanwei_traffic/
COPY scripts/artifact_manifest.py ./scripts/artifact_manifest.py
COPY services/central-edge-seqcls-service/app/ ./app/
COPY services/central-edge-seqcls-service/start.sh ./start.sh

ENV HOST=0.0.0.0 \
    PORT=8091 \
    SEQCLS_LOAD_WEIGHTS=false \
    SEQCLS_PACKAGE_DIR=/models/packages/minicpm5-1b-ustc-seqcls-v1 \
    SEQCLS_BASE_MODEL_PATH=/models/MiniCPM5-1B

EXPOSE 8091

CMD ["sh", "/app/start.sh"]

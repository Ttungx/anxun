FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple/ \
    PIP_TRUSTED_HOST=pypi.tuna.tsinghua.edu.cn \
    PIP_DEFAULT_TIMEOUT=120 \
    PIP_RETRIES=10

WORKDIR /app

RUN rm -f /etc/apt/sources.list.d/debian.sources \
    && printf 'deb https://deb.debian.org/debian trixie main\n' > /etc/apt/sources.list \
    && printf 'deb https://deb.debian.org/debian trixie-updates main\n' >> /etc/apt/sources.list \
    && printf 'deb https://deb.debian.org/debian-security trixie-security main\n' >> /etc/apt/sources.list \
    && printf 'Acquire::Retries "5";\nAcquire::https::Timeout "30";\nAcquire::ForceIPv4 "true";\n' > /etc/apt/apt.conf.d/80-retries \
    && for i in 1 2 3 4 5; do apt-get update && break || sleep 5; done \
    && for i in 1 2 3 4 5; do apt-get install -y --no-install-recommends --fix-missing gcc g++ && break || (apt-get clean && sleep 5); done \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install --prefer-binary -r requirements.txt

COPY app/ ./app/
COPY start.sh ./start.sh

ENV CC=gcc
ENV MODEL_PATH=/models/qwen3.5-0.8b
ENV MODEL_NAME=qwen3.5-0.8b
ENV VLLM_BASE_URL=http://127.0.0.1:8000
ENV ENABLE_ADAPTERS=false
ENV DEFAULT_ADAPTER=

EXPOSE 8090

CMD ["sh", "/app/start.sh"]

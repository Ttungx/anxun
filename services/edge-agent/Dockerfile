FROM python:3.10-slim

ENV PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple/ \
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
    && for i in 1 2 3 4 5; do apt-get install -y --no-install-recommends --fix-missing curl && break || (apt-get clean && sleep 5); done \
    && rm -rf /var/lib/apt/lists/*

COPY services/edge-agent/requirements.txt .

RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install -r requirements.txt

COPY tanwei_traffic/ ./tanwei_traffic/
COPY services/edge-agent/app/ ./app/

RUN mkdir -p /app/uploads

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

EXPOSE 8002

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8002"]

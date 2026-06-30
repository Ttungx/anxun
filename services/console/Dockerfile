FROM node:20-alpine AS frontend-builder

WORKDIR /app/frontend

COPY services/console/frontend/package.json services/console/frontend/package-lock.json services/console/frontend/.npmrc ./

RUN --mount=type=cache,target=/root/.npm \
    npm install --legacy-peer-deps

COPY services/console/frontend/ ./

RUN npm run build || npx vite build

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

COPY services/console/backend/requirements.txt ./
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install --prefer-binary -r requirements.txt

COPY services/console/backend/app/ ./app/
COPY data/test_traffic/demo_show/ ./demo-samples/
COPY --from=frontend-builder /app/frontend/dist ./static

RUN mkdir -p /app/uploads

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV EDGE_AGENT_URL=http://edge-agent:8002
ENV DEMO_SAMPLES_DIR=/app/demo-samples

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

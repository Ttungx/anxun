# llama.cpp Server Dockerfile
# Reproducible pinned-artifact runtime image
# Uses a locally staged tarball (fetched by fetch-llama-server.sh) with SHA-256 verification

ARG UBUNTU_VERSION=22.04

FROM ubuntu:${UBUNTU_VERSION}

ARG LLAMA_SERVER_SHA256=3da9511695825e46d56818d9a9e8694588db8345b2b3cdd122568e52d8ed0c51

ENV LD_LIBRARY_PATH=/opt/llama

COPY llama-server.tar.gz /tmp/llama-server.tar.gz

RUN printf '%s\n' \
    'deb http://mirrors.aliyun.com/ubuntu/ jammy main restricted universe multiverse' \
    'deb http://mirrors.aliyun.com/ubuntu/ jammy-security main restricted universe multiverse' \
    'deb http://mirrors.aliyun.com/ubuntu/ jammy-updates main restricted universe multiverse' \
    'deb http://mirrors.aliyun.com/ubuntu/ jammy-backports main restricted universe multiverse' \
    > /etc/apt/sources.list \
    && printf 'Acquire::Retries "5";\nAcquire::http::Timeout "30";\nAcquire::https::Timeout "30";\nAcquire::ForceIPv4 "true";\n' > /etc/apt/apt.conf.d/80-retries \
    && apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 1000 llm \
    && useradd --uid 1000 --gid llm --shell /bin/bash --create-home llm \
    && echo "${LLAMA_SERVER_SHA256}  /tmp/llama-server.tar.gz" | sha256sum -c - \
    && tar xzf /tmp/llama-server.tar.gz -C /tmp/ \
    && LLAMA_DIR="$(find /tmp -maxdepth 1 -type d -name 'llama-*' | head -1)" \
    && cp -a "${LLAMA_DIR}" /opt/llama \
    && ln -sf /opt/llama/llama-server /usr/local/bin/llama-server \
    && chmod +x /opt/llama/llama-server /usr/local/bin/llama-server \
    && rm -rf /tmp/llama-server.tar.gz "${LLAMA_DIR}"

COPY healthcheck.sh /healthcheck.sh
RUN chmod +x /healthcheck.sh \
    && mkdir -p /models \
    && chown -R llm:llm /models /healthcheck.sh /opt/llama

USER llm
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD ["/healthcheck.sh"]
ENTRYPOINT ["/usr/local/bin/llama-server"]
CMD ["--help"]

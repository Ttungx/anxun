FROM python:3.10-slim

WORKDIR /app

COPY requirements.txt ./
# vLLM is installed from requirements.txt.
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
COPY start.sh ./start.sh

ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV MODEL_PATH=/models/qwen3.5-0.8b
ENV MODEL_NAME=qwen3.5-0.8b
ENV VLLM_BASE_URL=http://127.0.0.1:8000
ENV ENABLE_ADAPTERS=false
ENV DEFAULT_ADAPTER=

EXPOSE 8090

CMD ["sh", "/app/start.sh"]

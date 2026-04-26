# central-edge-model-service

`central-edge-model-service` is the shared edge classification model runtime built on vLLM and HuggingFace weights.

## Runtime contract

- Host mount: `./model:/models:ro`
- In-container model path: `/models/qwen3.5-0.8b`
- Default model name: `qwen3.5-0.8b`
- External edge entrypoint: `/v1/chat/completions`
- Internal vLLM upstream base URL: `VLLM_BASE_URL` (default `http://127.0.0.1:8000`)
- Optional inbound API key: `API_KEY`
- Container startup launches a co-located vLLM OpenAI server, then exposes the proxy on `:8090`

## Adapter runtime

- `ENABLE_ADAPTERS=true` enables vLLM LoRA support at startup.
- `DEFAULT_ADAPTER` sets the adapter name the proxy forwards by default.
- `DEFAULT_ADAPTER_PATH` points to the mounted adapter directory for `--lora-modules`.
- `VLLM_MAX_LORA_RANK` controls the vLLM `--max-lora-rank` flag and defaults to `32`.
- When adapters are enabled and a request omits `model` or uses the base `MODEL_NAME`, the proxy forwards `DEFAULT_ADAPTER` instead.
- When adapters are disabled and a request omits `model`, the proxy forwards `MODEL_NAME`.

## Local run example

```bash
docker build -t central-edge-model-service:latest -f central-edge-model-service/Dockerfile ./central-edge-model-service
docker run --rm -p 8090:8090 -v ./model:/models:ro central-edge-model-service:latest
```

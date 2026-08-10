# central-edge-model-service

`central-edge-model-service` is the shared edge classification model runtime built on vLLM and HuggingFace weights.

## Runtime contract

- Compose host mount: `./training:/models:ro`
- In-container model path: `/models/qwen3.5-0.8b`
- Default model name: `qwen3.5-0.8b`
- External edge entrypoint: `/v1/chat/completions`
- Internal vLLM upstream base URL: `VLLM_BASE_URL` (default `http://127.0.0.1:8000`)
- Optional inbound API key: `API_KEY`
- Container startup launches a co-located vLLM server and starts the proxy on `:8090`; `/health` stays `starting` until upstream is ready.

## Adapter runtime

- `ENABLE_ADAPTERS=false` keeps the service on the base model only.
- `DEFAULT_ADAPTER` names an explicitly selected adapter; it is empty by default.
- `DEFAULT_ADAPTER_PATH` points vLLM at the selected read-only path; it is empty by default.
- An adapter is enabled only after its ModelPackage evidence is accepted. Local checkpoint presence does not make it the deployment default.
- `VLLM_MAX_LORA_RANK=32` controls the LoRA rank budget passed to `vllm serve`.
- When adapters are enabled, requests without a `model` or with the base `MODEL_NAME` are forwarded as `DEFAULT_ADAPTER`.
- When adapters are disabled and a request omits `model`, the proxy forwards `MODEL_NAME`.

## Proxy scope

- The proxy supports the non-streaming `POST /v1/chat/completions` path used by `edge-agent` today.
- Success responses are returned as JSON after buffering the upstream body.
- This is OpenAI-like for the current caller contract, not a full streaming-preserving compatibility layer.

## Local run example

```bash
docker build -t central-edge-model-service:latest services/central-edge-model-service
docker run --rm -p 8090:8090 -v ./training:/models:ro central-edge-model-service:latest
```

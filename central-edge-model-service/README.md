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

## v1 scope

- v1 serves only the base model.
- v1 does not load adapters.
- Adapter config switches are reserved for future versions:
  - `ENABLE_ADAPTERS=false`
  - `DEFAULT_ADAPTER=`
- v1 forwards OpenAI-compatible chat requests to the co-located vLLM server.

## Local run example

```bash
docker build -f central-edge-model-service/Dockerfile ./central-edge-model-service
docker run --rm -p 8090:8090 -v ./model:/models:ro central-edge-model-service:latest
```

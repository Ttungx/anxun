# central-edge-seqcls-service

Independent MiniCPM5-1B `SEQ_CLS` provider. It is not the CausalLM/OpenAI-compatible `central-edge-model-service`.

## Contract

- `GET /health` reports package id, manifest digest, load state and readiness. It does not return filesystem secrets.
- `POST /v1/classify` accepts `tanwei-seqcls-request/v1` and returns `tanwei-seqcls-prediction/v1`.
- Predictions are uncalibrated softmax. The service never emits a verdict or Incident.
- Default Compose profile does not start this service. Enable with `--profile seqcls`.
- `SEQCLS_LOAD_WEIGHTS=false` by default. Weight load is fail-closed and optional.

## Rollback

Stop the profile and keep `ENABLE_SEQCLS_SHADOW=false` on `edge-agent`. Do not delete the ModelPackage.

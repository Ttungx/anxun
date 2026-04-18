# Runtime Stability Hardening Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Harden the edge classification runtime by adding failing-path tests first, then making minimal fixes in `edge-agent`, `central-edge-model-service`, and compose contract coverage.

**Architecture:** Keep the existing `edge-agent -> central-edge-model-service -> vLLM` topology intact while tightening error boundaries and runtime contract checks. Each task starts with a focused failing test, then applies the smallest production change needed to make the behavior deterministic and regression-safe.

**Tech Stack:** Python 3.12, FastAPI, httpx, unittest/pytest, Docker Compose, vLLM

---

## File Map

- `edge-agent/app/classification_model_client.py`
  - OpenAI-compatible model client for edge classification requests and response parsing.
- `edge-agent/tests/test_model_client.py`
  - Regression coverage for model request payloads and client-side error mapping.
- `central-edge-model-service/app/main.py`
  - Proxy entrypoint, auth guard, request parsing, upstream forwarding, and HTTP error mapping.
- `central-edge-model-service/app/config.py`
  - Runtime defaults for model path, adapter reservation flags, and upstream timeout.
- `central-edge-model-service/tests/test_proxy.py`
  - Proxy-layer tests for auth, upstream failure mapping, and request validation.
- `central-edge-model-service/tests/test_config.py`
  - Config default tests for model path and adapter reservation flags.
- `tests/test_container_slimming_contracts.py`
  - Repo-level runtime contract assertions for compose wiring and central-agent isolation.

### Task 1: Harden `edge-agent` Model Client Failure Paths

**Files:**
- Modify: `edge-agent/tests/test_model_client.py`
- Modify: `edge-agent/app/classification_model_client.py`
- Test: `edge-agent/tests/test_model_client.py`

- [ ] **Step 1: Write the failing tests for missing content and non-string content**

```python
    async def test_chat_client_rejects_missing_message_content(self):
        transport = httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                json={"choices": [{"index": 0, "message": {}}]},
            )
        )

        async with httpx.AsyncClient(transport=transport, base_url="http://model") as http_client:
            client = OpenAICompatibleModelClient(
                base_url="http://model",
                model_name="qwen3.5-0.8b",
                http_client=http_client,
            )
            with self.assertRaises(ModelServiceError) as exc:
                await client.classify(
                    system_prompt="Return JSON only.",
                    user_prompt="Flow text here",
                    adapter_name="",
                    max_tokens=96,
                )

        self.assertEqual(exc.exception.error_code, "MODEL_SERVICE_UNAVAILABLE")
        self.assertIn("invalid response format", exc.exception.message)

    async def test_chat_client_rejects_non_string_message_content(self):
        transport = httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "index": 0,
                            "message": {"content": {"label": "Normal"}},
                        }
                    ]
                },
            )
        )

        async with httpx.AsyncClient(transport=transport, base_url="http://model") as http_client:
            client = OpenAICompatibleModelClient(
                base_url="http://model",
                model_name="qwen3.5-0.8b",
                http_client=http_client,
            )
            with self.assertRaises(ModelServiceError) as exc:
                await client.classify(
                    system_prompt="Return JSON only.",
                    user_prompt="Flow text here",
                    adapter_name="",
                    max_tokens=96,
                )

        self.assertEqual(exc.exception.error_code, "MODEL_SERVICE_UNAVAILABLE")
        self.assertIn("invalid response content", exc.exception.message)
```

- [ ] **Step 2: Run the new tests to verify they fail for the expected reason**

Run:

```bash
rtk /root/anxun/.venv/bin/python -m pytest -q \
  /root/anxun/edge-agent/tests/test_model_client.py -k "missing_message_content or non_string_message_content"
```

Expected:

```text
FAILED
```

or a mismatch showing the current parser does not distinguish these cases correctly yet.

- [ ] **Step 3: Add the failing test for connection-level upstream errors**

```python
    async def test_chat_client_raises_model_service_error_on_connect_error(self):
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: (_ for _ in ()).throw(
                    httpx.ConnectError("connection refused", request=request)
                )
            ),
            base_url="http://model",
        ) as http_client:
            client = OpenAICompatibleModelClient(
                base_url="http://model",
                model_name="qwen3.5-0.8b",
                timeout_seconds=3.0,
                http_client=http_client,
            )
            with self.assertRaises(ModelServiceError) as exc:
                await client.classify(
                    system_prompt="Return JSON only.",
                    user_prompt="Flow text here",
                    adapter_name="",
                    max_tokens=96,
                )

        self.assertEqual(exc.exception.error_code, "MODEL_SERVICE_UNAVAILABLE")
        self.assertIn("request failed", exc.exception.message)
```

- [ ] **Step 4: Run the connection-error test to verify it fails before implementation**

Run:

```bash
rtk /root/anxun/.venv/bin/python -m pytest -q \
  /root/anxun/edge-agent/tests/test_model_client.py -k "connect_error"
```

Expected:

```text
FAILED
```

if the current mapping does not yet normalize the message or exception path as intended.

- [ ] **Step 5: Implement the minimal parser and error mapping changes**

Update `edge-agent/app/classification_model_client.py` to keep the current request shape, but make the content extraction and HTTP error mapping explicit:

```python
        try:
            response = await client.post(
                f"{self.base_url.rstrip('/')}/v1/chat/completions",
                json=payload,
                headers=headers,
            )
            response.raise_for_status()
            response_data = response.json()
        except httpx.TimeoutException as exc:
            raise ModelServiceError(
                error_code="MODEL_SERVICE_UNAVAILABLE",
                message="Model service timeout",
            ) from exc
        except httpx.HTTPError as exc:
            raise ModelServiceError(
                error_code="MODEL_SERVICE_UNAVAILABLE",
                message=f"Model service request failed: {exc}",
            ) from exc

        try:
            choice = response_data["choices"][0]
            message = choice["message"]
            content = message["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ModelServiceError(
                error_code="MODEL_SERVICE_UNAVAILABLE",
                message="Model service returned invalid response format",
            ) from exc

        if not isinstance(content, str):
            raise ModelServiceError(
                error_code="MODEL_SERVICE_UNAVAILABLE",
                message="Model service returned invalid response content",
            )
```

- [ ] **Step 6: Run the focused client test file and confirm all tests pass**

Run:

```bash
rtk /root/anxun/.venv/bin/python -m pytest -q /root/anxun/edge-agent/tests/test_model_client.py
```

Expected:

```text
5 passed
```

or the updated total after adding the new tests.

- [ ] **Step 7: Commit the model client hardening**

Run:

```bash
rtk git add \
  /root/anxun/edge-agent/app/classification_model_client.py \
  /root/anxun/edge-agent/tests/test_model_client.py
rtk git commit -m "test: harden edge model client failure handling"
```

### Task 2: Harden `central-edge-model-service` Proxy Behavior

**Files:**
- Modify: `central-edge-model-service/tests/test_proxy.py`
- Modify: `central-edge-model-service/app/main.py`
- Test: `central-edge-model-service/tests/test_proxy.py`

- [ ] **Step 1: Write the failing test for malformed JSON request bodies**

```python
    def test_chat_completions_rejects_invalid_json_body(self):
        client = TestClient(main.app)

        response = client.post(
            "/v1/chat/completions",
            content=b"{not-json",
            headers={"Content-Type": "application/json"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["detail"], "Invalid JSON request body")
```

- [ ] **Step 2: Run the malformed JSON test to verify it fails first**

Run:

```bash
rtk /root/anxun/.venv/bin/python -m pytest -q \
  /root/anxun/central-edge-model-service/tests/test_proxy.py -k "invalid_json_body"
```

Expected:

```text
FAILED
```

because FastAPI currently returns its default parsing behavior or the route raises an unhandled error.

- [ ] **Step 3: Add failing tests for upstream timeout and HTTP 5xx mapping**

```python
    def test_chat_completions_maps_upstream_timeout_to_503(self):
        with patch.object(
            main,
            "_post_to_vllm",
            AsyncMock(side_effect=httpx.TimeoutException("boom")),
        ):
            client = TestClient(main.app)
            response = client.post(
                "/v1/chat/completions",
                json={"model": "qwen3.5-0.8b", "messages": [{"role": "user", "content": "hello"}]},
            )

        self.assertEqual(response.status_code, 503)
        self.assertIn("vLLM upstream unavailable", response.json()["detail"])

    def test_chat_completions_maps_upstream_http_error_to_503(self):
        request = httpx.Request("POST", "http://127.0.0.1:8000/v1/chat/completions")
        response = httpx.Response(500, request=request)

        with patch.object(
            main,
            "_post_to_vllm",
            AsyncMock(side_effect=httpx.HTTPStatusError("boom", request=request, response=response)),
        ):
            client = TestClient(main.app)
            result = client.post(
                "/v1/chat/completions",
                json={"model": "qwen3.5-0.8b", "messages": [{"role": "user", "content": "hello"}]},
            )

        self.assertEqual(result.status_code, 503)
```

- [ ] **Step 4: Run the new upstream failure tests to verify they fail**

Run:

```bash
rtk /root/anxun/.venv/bin/python -m pytest -q \
  /root/anxun/central-edge-model-service/tests/test_proxy.py -k "upstream_timeout or upstream_http_error"
```

Expected:

```text
FAILED
```

if the current implementation does not yet explicitly normalize all of these paths.

- [ ] **Step 5: Implement the minimal proxy request-validation and error mapping changes**

Update `central-edge-model-service/app/main.py` to normalize JSON parsing and upstream failures:

```python
from json import JSONDecodeError

@app.post("/v1/chat/completions")
async def chat_completions(
    request: Request,
    authorization: str | None = Header(default=None),
) -> JSONResponse:
    _verify_api_key(settings, authorization)

    try:
        payload = await request.json()
    except JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON request body") from exc

    try:
        body = await _post_to_vllm(payload)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"vLLM upstream unavailable: {exc}") from exc

    return JSONResponse(status_code=200, content=body)
```

- [ ] **Step 6: Run the full proxy test file and confirm it passes**

Run:

```bash
rtk /root/anxun/.venv/bin/python -m pytest -q /root/anxun/central-edge-model-service/tests/test_proxy.py
```

Expected:

```text
4 passed
```

or the updated total after adding the new cases.

- [ ] **Step 7: Commit the proxy hardening**

Run:

```bash
rtk git add \
  /root/anxun/central-edge-model-service/app/main.py \
  /root/anxun/central-edge-model-service/tests/test_proxy.py
rtk git commit -m "test: harden central edge proxy failure handling"
```

### Task 3: Lock Runtime Defaults and Compose Contracts

**Files:**
- Modify: `central-edge-model-service/tests/test_config.py`
- Modify: `tests/test_container_slimming_contracts.py`
- Test: `central-edge-model-service/tests/test_config.py`
- Test: `tests/test_container_slimming_contracts.py`

- [ ] **Step 1: Write the failing config test for upstream timeout and adapter reservation defaults**

```python
def test_settings_keep_proxy_runtime_defaults(monkeypatch):
    monkeypatch.delenv("UPSTREAM_TIMEOUT_SECONDS", raising=False)
    monkeypatch.delenv("VLLM_BASE_URL", raising=False)
    monkeypatch.delenv("ENABLE_ADAPTERS", raising=False)
    monkeypatch.delenv("DEFAULT_ADAPTER", raising=False)

    settings = Settings()

    assert settings.vllm_base_url == "http://127.0.0.1:8000"
    assert settings.upstream_timeout_seconds == 60.0
    assert settings.enable_adapters is False
    assert settings.default_adapter == ""
```

- [ ] **Step 2: Run the config test to verify it fails if coverage is missing**

Run:

```bash
rtk /root/anxun/.venv/bin/python -m pytest -q \
  /root/anxun/central-edge-model-service/tests/test_config.py -k "proxy_runtime_defaults"
```

Expected:

```text
FAILED
```

because the test does not exist yet.

- [ ] **Step 3: Add failing compose contract tests for adapter defaults and multi-edge wiring**

```python
def test_compose_keeps_adapter_slots_reserved_but_disabled_by_default():
    text = COMPOSE.read_text(encoding="utf-8")

    assert "ENABLE_ADAPTERS=false" in text
    assert "DEFAULT_ADAPTER=" in text
    assert "CLASSIFICATION_ADAPTER_NAME=" in text


def test_multi_edge_profiles_keep_shared_model_service_contract():
    text = COMPOSE.read_text(encoding="utf-8")

    assert "edge-agent-edge2:" in text
    assert "edge-agent-edge3:" in text
    assert text.count("CLASSIFICATION_MODEL_BASE_URL=http://central-edge-model-service:8090") >= 3
```

- [ ] **Step 4: Run the compose contract tests to verify they fail before implementation**

Run:

```bash
rtk /root/anxun/.venv/bin/python -m pytest -q \
  /root/anxun/tests/test_container_slimming_contracts.py -k "adapter_slots_reserved or multi_edge_profiles"
```

Expected:

```text
FAILED
```

because the test cases do not exist yet.

- [ ] **Step 5: Implement the minimal test additions without changing production config**

Update `central-edge-model-service/tests/test_config.py` and `tests/test_container_slimming_contracts.py` with the new assertions only:

```python
def test_settings_keep_proxy_runtime_defaults(monkeypatch):
    monkeypatch.delenv("UPSTREAM_TIMEOUT_SECONDS", raising=False)
    monkeypatch.delenv("VLLM_BASE_URL", raising=False)
    monkeypatch.delenv("ENABLE_ADAPTERS", raising=False)
    monkeypatch.delenv("DEFAULT_ADAPTER", raising=False)

    settings = Settings()

    assert settings.vllm_base_url == "http://127.0.0.1:8000"
    assert settings.upstream_timeout_seconds == 60.0
    assert settings.enable_adapters is False
    assert settings.default_adapter == ""


def test_compose_keeps_adapter_slots_reserved_but_disabled_by_default():
    text = COMPOSE.read_text(encoding="utf-8")

    assert "ENABLE_ADAPTERS=false" in text
    assert "DEFAULT_ADAPTER=" in text
    assert "CLASSIFICATION_ADAPTER_NAME=" in text


def test_multi_edge_profiles_keep_shared_model_service_contract():
    text = COMPOSE.read_text(encoding="utf-8")

    assert "edge-agent-edge2:" in text
    assert "edge-agent-edge3:" in text
    assert text.count("CLASSIFICATION_MODEL_BASE_URL=http://central-edge-model-service:8090") >= 3
```

No production code change is expected in this task unless a test reveals an actual config regression.

- [ ] **Step 6: Run the targeted config and contract suites**

Run:

```bash
rtk /root/anxun/.venv/bin/python -m pytest -q \
  /root/anxun/central-edge-model-service/tests/test_config.py \
  /root/anxun/tests/test_container_slimming_contracts.py
```

Expected:

```text
all tests passed
```

with an updated total reflecting the added cases.

- [ ] **Step 7: Commit the runtime contract test coverage**

Run:

```bash
rtk git add \
  /root/anxun/central-edge-model-service/tests/test_config.py \
  /root/anxun/tests/test_container_slimming_contracts.py
rtk git commit -m "test: lock runtime defaults and compose contracts"
```

### Task 4: Run the Stability Verification Bundle

**Files:**
- Verify only: `edge-agent/tests/test_model_client.py`
- Verify only: `central-edge-model-service/tests/test_proxy.py`
- Verify only: `central-edge-model-service/tests/test_config.py`
- Verify only: `tests/test_container_slimming_contracts.py`
- Verify only: `docker-compose.yml`

- [ ] **Step 1: Run the combined targeted verification suite**

Run:

```bash
rtk /root/anxun/.venv/bin/python -m pytest -q \
  /root/anxun/edge-agent/tests/test_model_client.py \
  /root/anxun/central-edge-model-service/tests/test_proxy.py \
  /root/anxun/central-edge-model-service/tests/test_config.py \
  /root/anxun/tests/test_container_slimming_contracts.py
```

Expected:

```text
all tests passed
```

- [ ] **Step 2: Render the effective compose config**

Run:

```bash
rtk docker compose config
```

Expected:

```text
services:
  central-edge-model-service:
  edge-agent:
  central-agent:
```

with `./model:/models:ro`, `MODEL_PATH=/models/qwen3.5-0.8b`, `ENABLE_ADAPTERS=false`, and `EXTERNAL_LLM_*` still present.

- [ ] **Step 3: Run the repo scan for forbidden runtime regressions**

Run:

```bash
rtk rg -n "LLM_SERVICE_URL|LLM_SERVICE_UNAVAILABLE|llm-service|GGUF|llama\\.cpp" /root/anxun \
  --glob '!docs/superpowers/completed/**' \
  --glob '!docs/exec-plans/completed/**'
```

Expected:

```text
matches only in historical migration docs, active spec/plan background text, or negative anti-regression assertions
```

- [ ] **Step 4: If implementation changed runtime behavior, sync docs or tech debt minimally**

If needed, update one of the following:

```text
/root/anxun/docs/exec-plans/tech-debt.md
/root/anxun/docs/superpowers/specs/2026-04-18-runtime-stability-hardening-design.md
```

Only record verified findings from this implementation pass. Do not broaden scope.

- [ ] **Step 5: Commit any final doc sync**

Run:

```bash
rtk git add /root/anxun/docs/exec-plans/tech-debt.md \
  /root/anxun/docs/superpowers/specs/2026-04-18-runtime-stability-hardening-design.md
rtk git commit -m "docs: sync runtime stability hardening notes"
```

Skip this commit if no docs changed.

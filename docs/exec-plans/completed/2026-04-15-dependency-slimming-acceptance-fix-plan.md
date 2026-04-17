# Dependency Slimming Acceptance Fix Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Close the two remaining acceptance blockers in the dependency-slimming work so the branch is buildable from a clean checkout and preserves existing fallback behavior.

**Architecture:** Keep the slimming direction, but repair delivery semantics. `llm-service` must move from a manual "put binary here first" contract to a reproducible pinned-artifact build path, and the `requests -> httpx` migration must preserve the old fallback behavior for both transport failures and HTTP 4xx/5xx responses.

**Tech Stack:** Docker, Docker Compose, Ubuntu-based runtime image, FastAPI, `httpx`, `unittest`, `pytest`

---

## Acceptance Findings To Fix

1. `llm-service` is not buildable from a clean checkout.
   - Current blocker: `llm-service/Dockerfile` uses `COPY vendor/llama-server /usr/local/bin/llama-server`.
   - Current blocker: `llm-service/vendor/README.md` says the binary must be staged manually and is not stored in git.
   - Independent verification failed with:

   ```text
   COPY failed: file not found in build context or excluded by .dockerignore: stat vendor/llama-server: file does not exist
   ```

2. The `requests -> httpx` refactor changed runtime error handling.
   - `console/backend/app/central_client.py` now calls `raise_for_status()`, but callers only catch `httpx.RequestError`.
   - `httpx.HTTPStatusError` is not a subclass of `httpx.RequestError`; it subclasses `httpx.HTTPError`.
   - Same issue exists in `console/backend/app/main.py` during edge-agent upload / polling.
   - Result: 4xx/5xx responses can escape the old fallback path instead of degrading cleanly.

---

## Guardrails

- Only touch dependency-slimming files plus tests/docs needed to prove the fixes.
- Do not touch unrelated dirty docs and deleted `docs/superpowers/*` files from other threads.
- Do not commit until all verification commands in this document pass.
- Preserve the slimming direction:
  - keep narrow Docker build contexts,
  - keep `edge-agent` package slimming,
  - keep `console/backend` on `httpx`,
  - do not reintroduce source compilation of `llama.cpp`.

---

## Files To Touch

- Modify: `llm-service/Dockerfile`
- Modify: `llm-service/README.md`
- Modify: `tests/test_container_slimming_contracts.py`
- Modify: `console/backend/app/central_client.py`
- Modify: `console/backend/app/main.py`
- Modify: `console/backend/tests/test_control_plane.py`
- Optional create: `llm-service/llama-server.lock`

If a different file is needed, keep it tightly scoped to these two fixes.

---

### Task 1: Make `llm-service` buildable from a clean checkout

**Files:**
- Modify: `llm-service/Dockerfile`
- Modify: `llm-service/README.md`
- Modify: `tests/test_container_slimming_contracts.py`
- Optional create: `llm-service/llama-server.lock`

- [ ] **Step 1: Write the failing contract tests for reproducible pinned delivery**

Extend `tests/test_container_slimming_contracts.py` so Task 3 is no longer considered complete just because the Dockerfile contains `COPY vendor/llama-server`.

Add checks with this intent:

```python
def test_llm_service_dockerfile_uses_pinned_fetch_or_pinned_base_image():
    text = LLM_DOCKERFILE.read_text(encoding="utf-8")

    assert "git clone" not in text
    assert "cmake --build" not in text
    assert "COPY vendor/llama-server" not in text
    assert (
        "LLAMA_SERVER_URL" in text and "LLAMA_SERVER_SHA256" in text
    ) or "FROM " in text and "@sha256:" in text


def test_llm_service_readme_no_longer_requires_manual_vendor_seed():
    text = (ROOT / "llm-service" / "README.md").read_text(encoding="utf-8")

    assert "vendor/llama-server 已就位" not in text
    assert "手动" not in text or "仅用于离线覆盖" in text
    assert "sha256" in text.lower()
```

If you create `llm-service/llama-server.lock`, also add:

```python
def test_llm_service_lockfile_records_pinned_artifact():
    text = (ROOT / "llm-service" / "llama-server.lock").read_text(encoding="utf-8")

    assert "url=" in text
    assert "sha256=" in text
```

- [ ] **Step 2: Run the contract test and verify it fails before implementation**

Run:

```bash
rtk /root/anxun/.venv/bin/python -m pytest tests/test_container_slimming_contracts.py -q
```

Expected:

- FAIL because current Dockerfile still depends on `COPY vendor/llama-server`
- FAIL because current README still requires manual vendor staging

- [ ] **Step 3: Replace the manual vendor contract with a reproducible pinned artifact path**

Use one of these two implementations. Prefer A.

Implementation A: download a pinned release artifact during build and verify checksum.

Requirements:

- Remove `COPY vendor/llama-server /usr/local/bin/llama-server`
- Add pinned metadata in one place:
  - either `ARG LLAMA_SERVER_URL=...` and `ARG LLAMA_SERVER_SHA256=...`,
  - or a committed `llm-service/llama-server.lock` read by the Dockerfile build process
- The artifact must be immutable enough for reproducibility:
  - exact release URL, not a "latest" URL
  - exact SHA-256 verification
- Keep the runtime image lean and non-root
- Keep the existing healthcheck behavior

Concrete Dockerfile shape:

```dockerfile
ARG UBUNTU_VERSION=22.04
FROM ubuntu:${UBUNTU_VERSION}

ARG LLAMA_SERVER_URL=<exact-release-asset-url>
ARG LLAMA_SERVER_SHA256=<exact-sha256>

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 1000 llm \
    && useradd --uid 1000 --gid llm --shell /bin/bash --create-home llm

RUN curl -fsSL "${LLAMA_SERVER_URL}" -o /usr/local/bin/llama-server \
    && echo "${LLAMA_SERVER_SHA256}  /usr/local/bin/llama-server" | sha256sum -c - \
    && chmod +x /usr/local/bin/llama-server

COPY healthcheck.sh /healthcheck.sh
RUN chmod +x /healthcheck.sh \
    && mkdir -p /models \
    && chown -R llm:llm /models /healthcheck.sh

USER llm
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 CMD ["/healthcheck.sh"]
ENTRYPOINT ["/usr/local/bin/llama-server"]
CMD ["--help"]
```

Implementation B: use a digest-pinned upstream runtime image.

Requirements:

- Only acceptable if the image reference is digest-pinned: `image@sha256:...`
- Do not use mutable tags alone
- Update docs and tests to assert digest pinning

Do not keep the current "manual local binary not in git" requirement as the primary path. That is the blocker.

- [ ] **Step 4: Update `llm-service/README.md` to match the new build contract**

The README must explicitly say:

- clean checkout can build without manual `vendor/llama-server` seeding
- which exact pinned artifact is used
- where the checksum lives
- how to override the pinned source for emergency mirrors
- that source compilation is no longer part of normal image build

If you keep an offline override path, document it as optional, not required.

- [ ] **Step 5: Prove the image actually builds**

Run:

```bash
rtk env DOCKER_BUILDKIT=0 docker build -f llm-service/Dockerfile ./llm-service
```

Expected:

- PASS
- no `git clone`
- no `cmake --build`
- no missing `vendor/llama-server`

- [ ] **Step 6: Re-run the slimming contract test**

Run:

```bash
rtk /root/anxun/.venv/bin/python -m pytest tests/test_container_slimming_contracts.py -q
```

Expected:

- PASS

---

### Task 2: Restore fallback behavior for `httpx` transport and HTTP status failures

**Files:**
- Modify: `console/backend/app/central_client.py`
- Modify: `console/backend/app/main.py`
- Modify: `console/backend/tests/test_control_plane.py`

- [ ] **Step 1: Add failing regression tests for `HTTPStatusError`**

Extend `console/backend/tests/test_control_plane.py` with focused tests that simulate a non-2xx response and verify the old degraded behavior still happens.

Add tests with this intent:

```python
def test_central_client_list_edges_falls_back_on_http_status_error(self):
    response = httpx.Response(503, request=httpx.Request("GET", "http://central/api/v1/edges"))
    error = httpx.HTTPStatusError("503", request=response.request, response=response)

    with patch.object(central_client.CentralAgentClient, "_get", side_effect=error):
        client = central_client.CentralAgentClient("http://central", logging.getLogger("test"))
        payload = client.list_edges()

    self.assertTrue(payload)


def test_central_client_get_case_returns_unavailable_shape_on_http_status_error(self):
    response = httpx.Response(404, request=httpx.Request("GET", "http://central/api/v1/cases/case-1"))
    error = httpx.HTTPStatusError("404", request=response.request, response=response)

    with patch.object(central_client.CentralAgentClient, "_get", side_effect=error):
        client = central_client.CentralAgentClient("http://central", logging.getLogger("test"))
        payload = client.get_case("case-1")

    self.assertEqual(payload["status"], "unavailable")


def test_process_detection_uses_mock_result_on_edge_agent_http_status_error(self):
    ...
```

The upload / polling test in `app.main` should prove that:

- when `httpx.post(...).raise_for_status()` raises `HTTPStatusError`, processing falls back to mock data,
- the task finishes as `"completed"`,
- `result` is populated,
- the code does not bubble an exception to the outer task wrapper.

- [ ] **Step 2: Run the failing tests**

Run:

```bash
rtk /root/anxun/.venv/bin/python -m unittest console.backend.tests.test_control_plane -v
```

Expected:

- FAIL because current code only catches `httpx.RequestError`

- [ ] **Step 3: Fix exception boundaries in `console/backend/app/central_client.py`**

Update the client so fallback logic catches both transport errors and status-code errors.

Implementation rule:

- Replace `except httpx.RequestError` with `except httpx.HTTPError` everywhere this client is intentionally degrading to fallback/mock behavior.

This applies to the methods that currently promise degraded behavior instead of hard failure:

- `list_edges`
- `get_latest_report`
- `list_edge_reports`
- `analyze_edge`
- `analyze_network`
- `list_cases`
- `get_case`
- `trigger_case_review`
- `list_corrections`

Also keep the nested latest-report fallback inside `list_edges` / `analyze_network` aligned with the same rule.

- [ ] **Step 4: Fix exception boundaries in `console/backend/app/main.py`**

The detection pipeline should treat non-2xx edge-agent responses the same way it treats connection failures.

Make these adjustments:

- Change the edge-agent fallback catch from `except httpx.RequestError` to `except httpx.HTTPError`
- Call `raise_for_status()` on polling/result responses too, so all non-2xx replies enter the same fallback path

Concrete target shape:

```python
status_response = httpx.get(...)
status_response.raise_for_status()
status_data = status_response.json()

result_response = httpx.get(...)
result_response.raise_for_status()
tasks[task_id]["result"] = result_response.json()
```

- [ ] **Step 5: Re-run the console backend regression suite**

Run:

```bash
rtk /root/anxun/.venv/bin/python -m unittest console.backend.tests.test_control_plane -v
```

Expected:

- PASS
- new `HTTPStatusError` regression tests pass
- existing scoped network-analysis tests still pass

---

### Task 3: Final acceptance sweep for the slimming branch

**Files:**
- Modify only if needed for docs alignment after Tasks 1-2

- [ ] **Step 1: Run the complete acceptance command set**

Run:

```bash
rtk /root/anxun/.venv/bin/python -m pytest tests/test_container_slimming_contracts.py edge-agent/tests/test_traffic_tokenizer.py edge-agent/tests/test_pipeline_reporting.py -q
rtk /root/anxun/.venv/bin/python -m unittest console.backend.tests.test_control_plane -v
rtk docker compose config >/tmp/anxun-compose-config.txt
rtk env DOCKER_BUILDKIT=0 docker build -f llm-service/Dockerfile ./llm-service
```

Expected:

- all tests pass
- compose config succeeds
- `llm-service` image build succeeds from clean checkout state

- [ ] **Step 2: Write the acceptance summary**

Report back with:

- exact files changed
- exact verification commands run
- whether `llm-service` now builds without manual artifact staging
- whether 4xx/5xx fallback behavior is restored
- any residual risks

- [ ] **Step 3: Do not commit automatically**

Stop after verification and wait for review. Do not commit as part of this repair pass.

---

## Definition Of Done

- `llm-service` builds with `rtk env DOCKER_BUILDKIT=0 docker build -f llm-service/Dockerfile ./llm-service`
- the build no longer requires manually placing `vendor/llama-server` into the repo first
- `tests/test_container_slimming_contracts.py` asserts the real delivery contract instead of the broken one
- `console/backend` catches `httpx.HTTPError` anywhere fallback behavior is intended
- non-2xx edge-agent / central-agent responses follow the same degraded path as connection failures
- verification commands all pass

---

## Notes For The Implementer

- Prefer the smallest fix that restores acceptance.
- Keep the dependency-slimming branch focused; this is not the time for unrelated refactors.
- If you choose the pinned-download route for `llm-service`, record the exact upstream artifact URL and SHA-256 in code or a committed lock file so the build is auditable.
- If the exact pinned artifact cannot be established safely, stop and report that blocker instead of silently keeping the broken manual-vendor contract.

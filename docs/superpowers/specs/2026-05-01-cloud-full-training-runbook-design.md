# Cloud Full Training Runbook Expansion Design

## Status

Validated through interactive brainstorming on 2026-05-01.

## Goal

Expand `model/train/docs/cloud-full-training-runbook.md` into a single end-to-end operator manual that is sufficient, on its own, for completing the full cloud training task on the target runtime:

- Ubuntu 22.04
- CUDA 12.8.1
- Python 3.11
- Torch 2.9.1
- image tag `1.35.0`

The finished document must cover the full path from a fresh training machine to a validated adapter loaded by `central-edge-model-service`.

## One-Sentence Outcome

An engineer with no prior context can follow one document to prepare the host, install dependencies, place training assets, run `modelscope_full` data preparation and training, perform offline evaluation, attach the adapter to `central-edge-model-service`, verify request/response correctness, and preserve the evidence needed for a Go / No-Go decision.

## Brownfield Context

The design is constrained by these current repo facts:

- `model/train/docs/cloud-full-training-runbook.md` already exists, but it assumes too much prior setup and is not yet a zero-context execution document.
- `model/train/edge_trafficllm_vllm/scripts/prepare_edge_dataset.py` is the current stage-2 dataset entrypoint and only consumes datasets listed in the selected profile.
- `model/train/edge_trafficllm_vllm/configs/modelscope_full.json` currently selects six mapped datasets for first-phase contract training rather than all TrafficLLM datasets.
- `model/train/edge_trafficllm_vllm/scripts/modelscope_train.py` is only a thin wrapper over `train_edge_adapter.py`.
- `model/train/new_tun/train/train_qwen_lora.py` is the real LoRA training core and therefore defines the true dependency surface and model-loading behavior.
- `model/train/edge_trafficllm_vllm/scripts/check_local_smoke_prereqs.py` exists, but today it only validates package imports plus config/tokenizer compatibility, not full model loading.
- `central-edge-model-service` is the current runtime boundary for adapter validation and must remain part of the documented acceptance path.

## Scope

The expanded runbook must include:

- host prerequisites and explicit assumptions for the target cloud image
- directory layout conventions and environment variables
- repository checkout steps
- training asset placement requirements
- Python environment creation
- package installation commands
- compatibility checks for `qwen3_5`
- dataset preparation commands
- training dry-run and real-run commands
- offline evaluation commands
- adapter artifact inspection
- service-side adapter wiring and request validation
- evidence capture requirements
- common failure cases and recovery guidance
- a compact sequential checklist at the end

The expanded runbook must not include:

- changes to training logic
- changes to label mapping or profile definitions
- changes to runtime service code
- generic multi-environment instructions that weaken the concrete target environment guidance

## Primary User Model

The document should assume the operator:

- can use a shell competently
- does not know repo-specific training flow details
- should not need to read other docs to complete the task
- needs exact commands, expected checks, and explicit replacement points

The document should not assume:

- prior local setup knowledge
- hidden environment variables
- implicit directory structure beyond what the runbook defines
- that asset paths already happen to match the examples

## Recommended Approach

The runbook should be rewritten as a single-file, environment-specific procedural manual.

### Why This Approach

- The user explicitly wants one document that is sufficient on its own.
- Splitting setup, training, and validation across multiple files would preserve ambiguity and force context-switching.
- The target environment is concrete enough that generic instructions would reduce correctness rather than improve reuse.

## Rejected Alternatives

### Option 1: Keep the current runbook and add a short prerequisites section

Rejected because it still leaves too much implicit:

- package installation order
- asset placement
- environment bootstrap
- service validation commands
- failure diagnosis

### Option 2: Split into setup guide plus service validation appendix

Rejected because it violates the stated requirement that one document should be enough to execute the full task.

## Document Structure

The rewritten runbook should use the following structure.

### 1. Purpose and Success Criteria

State that the document covers the full closed loop:

- machine preparation
- environment preparation
- training preparation
- full training
- offline evaluation
- service-side adapter validation

Define success in operational terms rather than prose:

- adapter artifact exists
- offline report exists
- service loads adapter
- service returns contract-valid JSON
- evidence bundle is complete

### 2. Target Environment and Assumptions

Lock the document to:

- Ubuntu 22.04
- CUDA 12.8.1
- Python 3.11
- Torch 2.9.1 base environment
- cloud image tag `1.35.0`

State what is assumed to already exist on the host:

- NVIDIA driver compatible with CUDA runtime
- `git`
- basic shell utilities

State what the document will create:

- working directories
- virtual environment
- training outputs
- reports

### 3. Directory Layout and Variables

Define one concrete top-level workspace convention, for example:

- `/mnt/workspace/anxun`
- `/mnt/workspace/assets`

Then expose all commands through shell variables so the operator can adapt paths without rewriting commands line-by-line.

This section must standardize variables for:

- repo root
- dataset root
- base model path
- stage1 adapter path
- prepared data path
- output adapter path
- report path
- service adapter mount path

### 4. Repository and Asset Preparation

This section must cover:

- cloning the repo
- switching to the intended commit or branch
- placing `TrafficLLM_Datasets`
- placing `qwen3.5-0.8b`
- placing stage1 adapter assets
- verifying the required directories exist

This section must explicitly distinguish:

- repo-tracked code
- local training assets
- output artifacts generated by the run

### 5. Python Environment Creation and Package Installation

This section must be exact for the target image.

It must include:

- creating a dedicated `venv`
- activating it
- upgrading `pip`, `setuptools`, `wheel`
- installing repo training dependencies from `model/train/new_tun/requirements.txt`
- installing `trl`, if not already pulled by the requirements file
- optionally installing `modelscope` only if the user will run a true ModelScope-hosted job path

It must also acknowledge the current package reality:

- the repo currently points to `model/train/new_tun/requirements.txt`
- some older docs mention `requirements-colab.txt`, which should not be used as the canonical source here unless verified and restored

### 6. Preflight and Compatibility Checks

This section must require both:

- the existing prereq script
- a full model load probe that mirrors `train_qwen_lora.py`

The probe must validate:

- `AutoConfig`
- `AutoTokenizer`
- `AutoModelForImageTextToText` attempt
- fallback `AutoModelForCausalLM`

The section must explain why this matters:

- `qwen3_5` breakage can pass shallow checks and still fail at actual training start

### 7. Data Preparation

This section must show:

- the exact `prepare_edge_dataset.py` command for `modelscope_full`
- how to inspect `manifest.json`
- how to sample `train.jsonl` / `eval.jsonl`
- how to confirm the selected six datasets are actually reflected in produced rows where applicable

It must also explain why the runbook only lists six datasets:

- `modelscope_full` is the selected first-phase profile
- it is not intended to enumerate all datasets present under `TrafficLLM_Datasets`

### 8. Full Training Execution

This section must provide:

- the dry-run command
- the real training command
- optional logging redirection
- guidance on using `tee`
- minimum expected outputs
- how to tell the difference between startup, active training, checkpoint save, and fatal exit

It must explicitly note that `modelscope_train.py` is just a wrapper and that the true behavior comes from `train_qwen_lora.py`.

### 9. Offline Evaluation

This section must cover:

- the exact `evaluate_edge_adapter.py` invocation
- where to write the report
- how to read the most important metrics
- what counts as unacceptable regression

It should explain that evaluation is not a substitute for service validation, but it is still required evidence.

### 10. Service Integration and Runtime Validation

This section must cover:

- generating adapter env with `render_service_env.py`
- placing the adapter where `central-edge-model-service` can mount it
- starting or restarting the service with adapter variables
- verifying health
- sending at least one real request
- checking returned JSON fields

It must keep scope to the current service contract and avoid inventing new deployment paths.

### 11. Evidence Bundle

This section must define a concrete evidence directory and list exactly what to store there:

- environment snapshot
- package versions
- `nvidia-smi`
- commit SHA
- `manifest.json`
- training log
- report JSON
- adapter file listing
- rendered env snippet
- request/response sample

### 12. Failure Handling

This section must include concrete failure categories:

- package import failure
- `qwen3_5` load failure
- missing dataset directories
- empty generated dataset
- CUDA OOM
- interrupted training
- adapter not loading in service
- invalid response contract

Each category should say:

- what symptom to look for
- what it usually means
- what to check first

### 13. Sequential Checklist

End with a concise ordered checklist that an operator can use as a final run sheet.

## Command Style Requirements

All commands in the runbook must:

- be copy-paste ready
- be shown with concrete example paths
- mark the variables that must be changed for another environment
- avoid hidden assumptions about current working directory where possible

The runbook should prefer:

- `python -m pip ...` for package installs
- explicit `source .venv/bin/activate`
- explicit `cd "$REPO_ROOT"` or absolute paths
- log capture with `tee`

## Validation Requirements for the Documentation Itself

When the runbook rewrite is implemented, it should be checked for:

- no stale references to non-existent dependency files unless clearly marked historical
- no conflicting path conventions
- no assumption that the reader already knows local validation history
- no missing command at any major phase transition
- no section that says “do X” without the exact shell command required to do X

## Risks and Constraints

The main risks are:

- the target image may already bundle packages that conflict with the requested training stack
- `transformers` compatibility with `qwen3_5` remains the highest-risk environment issue
- service validation may require a host-specific deployment path not currently documented elsewhere

The design response is:

- make the `venv` explicit
- make all preflight checks explicit
- keep path variables centralized
- keep the service validation path constrained to current repo behavior

## Acceptance Criteria

This design is successful when the rewritten runbook:

- stands alone as the only document needed for the full training + validation task
- contains explicit setup commands for the target cloud image
- contains explicit package installation commands
- contains exact commands for every major execution phase
- matches the repo’s current scripts and dependency files
- includes service-side validation rather than stopping at adapter generation
- is concrete enough that an operator can execute it linearly without reading source code first

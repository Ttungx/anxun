# Local Training, Validation, and Dual Optimization Design

## Status

Validated through interactive brainstorming on 2026-04-25.

## Goal

Design a first-phase local optimization program that jointly improves:

- the model training path for a TrafficLLM-derived adapter tailored to this repo
- the project runtime path that consumes that adapter in `central-edge-model-service` and `edge-agent`

The design prioritizes:

1. minimizing false negatives on malicious traffic
2. improving robustness on drift, unseen traffic, and future-stage attacks
3. evaluating overall quality with per-label and macro-style metrics
4. keeping false positives bounded and explainable rather than blindly minimized

## One-Sentence Outcome

The first phase produces a locally trained small-sample adapter, offline evaluation results with meaningful comparison baselines, and a local `central-edge-model-service` deployment that loads the adapter and returns JSON conforming to the edge classification contract.

## Brownfield Context

The design is anchored on these current repo facts:

- `model/train/new_tun/train/train_qwen_lora.py` is the most reusable LoRA training core already present in the repo.
- `model/train/TrafficLLM_Datasets/` is the local source-of-truth dataset bundle for TrafficLLM-style training data.
- `edge-agent/app/classification_contract.py` is the runtime contract source of truth for classifier output shape and allowed labels.
- `edge-agent/app/classification_guardrails.py` shows the current runtime bias toward safety-preserving overrides, especially when low-confidence `Normal` decisions conflict with other signals.
- `central-edge-model-service/start.sh` currently launches the base model only, while adapter-oriented runtime support is still effectively incomplete.
- `central-edge-model-service/app/config.py` already reserves `ENABLE_ADAPTERS` and `DEFAULT_ADAPTER`, which makes adapter runtime integration a natural next step.
- `model/train/new_tun/infer/` demonstrates TrafficLLM-style task routing, but that output format does not match the repo's edge classification contract and should not be used as the final runtime shape.

## Optimization Priority Order

The design fixes the optimization order as:

- primary objective: malicious recall first
- secondary objective: drift and unseen-data robustness
- overall scorecard: macro and per-label F1-style evaluation
- safety constraint: false positives must stay bounded, interpretable, and tunable

This ordering is intentional. The current runtime already behaves conservatively, and the system is better served by a controlled rise in `Suspicious` than by allowing high-risk flows to collapse into `Normal`.

## First-Phase Scope

The first phase is a local, testable, minimum closed loop. It includes:

- contract-aligned data reconstruction from TrafficLLM datasets
- local small-sample adapter training
- local offline testing on structured evaluation splits
- local adapter loading inside `central-edge-model-service`
- local JSON output verification against the edge classification contract
- local comparison of baseline and optimized variants

The first phase does not include:

- a full continual-learning platform
- production-scale cloud training as a required completion condition
- multi-adapter online routing as a first-class runtime architecture
- broad `edge-agent` pipeline redesign
- complex multi-model orchestration

## Local Pass Line

The local phase is considered passed only when all of the following are true:

- a small-sample training run produces a usable adapter artifact
- the local test set produces recorded metrics, not just a training log
- local `central-edge-model-service` loads the adapter successfully
- the service returns JSON that conforms to the contract expected by `edge-agent`

## Architectural Strategy

The design splits the work into two coordinated optimization lines instead of treating everything as a single undifferentiated training task.

### Optimization Line 1: Training Optimization

This line adapts TrafficLLM data and training logic into a repo-specific adapter.

Its responsibilities are:

- reconstruct raw TrafficLLM task data into a unified label space aligned to the repo contract
- preserve useful dual-stage intuition from TrafficLLM while converging to a single adapter deliverable for this repo
- train outputs toward the repo's JSON classification contract instead of the `new_tun` task-router schema
- make local smoke and small-run training reproducible
- produce offline metrics that expose where recall, drift robustness, and false positives actually move

Its final first-phase deliverable is one repo-specific adapter, not a TrafficLLM multi-task adapter family.

### Optimization Line 2: Project Optimization

This line modifies the repo runtime to use the adapter effectively and safely.

Its responsibilities are:

- load the base model plus default adapter in `central-edge-model-service`
- preserve an OpenAI-compatible chat interface for the rest of the project
- align runtime prompts to training-time expectations
- treat `Suspicious` as a legitimate and intentional decision state
- make guardrail behavior configurable enough to support calibration instead of hard-coded stagnation
- expose a runtime path where baseline and optimized behavior can be compared without changing the overall repo architecture

### Feedback Loop Between the Two Lines

The design assumes a tight loop:

- training produces adapter artifacts and structured offline results
- runtime evaluation surfaces hard malicious misses, hard benign false positives, and overuse or underuse of `Suspicious`
- those cases feed back into dataset reconstruction, weighting, prompt alignment, and threshold calibration

The optimization target is therefore the combined system:

- data representation
- training objective
- runtime interpretation
- evaluation method

not just the raw model weights.

## Data Reconstruction Design

The TrafficLLM assets should not be consumed in their original form without restructuring.

### Data Layers

The first phase should treat data as three layers:

1. semantic base layer
   - source: `model/train/TrafficLLM_Datasets/instructions/instruction.json`
   - purpose: preserve task-understanding behavior from the original TrafficLLM dual-stage pattern

2. core detection layer
   - preferred datasets: `MTD`, `BND`, `WAD`, `AAD`, `MDD`, and `CD`
   - purpose: drive the first-phase detection adapter toward this repo's risk-sensitive classification tasks

3. auxiliary generalization layer
   - supporting datasets: `EVD`, `TBD`, `EAC`, and `WF`
   - purpose: inject harder benign and heterogeneous traffic structure so the model does not overfit to a narrow malicious-vs-benign worldview

The auxiliary layer is useful, but it should be lower priority than the core detection layer in the first phase.

### Unified Label Space

The runtime label space remains:

- `Malware`
- `Exploit`
- `C2`
- `Scan`
- `DDoS`
- `Suspicious`
- `Normal`

Data mapping must not be a naive one-to-one rewrite. The design distinguishes:

- direct mappings for samples with obvious alignment
- weak-supervision mappings when original task labels imply a likely contract label
- uncertain mappings that intentionally land in `Suspicious` instead of fabricating precision

The design explicitly prefers a conservative uncertain mapping over brittle forced specificity.

### Dataset Format Handling

The first-phase data pipeline must support all formats currently present in `TrafficLLM_Datasets/`, including:

- JSON arrays
- JSONL-style files
- multi-line JSON object records
- single mapping files for label dictionaries

The pipeline must not assume that `.json` means a single JSON array.

## Training Objective Design

The training target should align directly to the edge classification contract rather than to the `new_tun` router schema.

### Target Output Shape

The adapter should be trained toward a JSON object with this logical shape:

```json
{
  "label": "Malware|Exploit|C2|Scan|DDoS|Suspicious|Normal",
  "confidence": 0.0,
  "rationale": "...",
  "evidence_signals": ["..."]
}
```

This has four design advantages:

- the training target matches the runtime output contract
- offline evaluation can include both classification quality and JSON compliance
- local service validation becomes meaningful instead of synthetic
- prompt alignment becomes much simpler

### Dual-Stage Principle, Single-Adapter Deliverable

The design keeps the original TrafficLLM intuition:

- stage 1 injects task-understanding and security-analysis semantics
- stage 2 aligns to repo-specific contract-driven classification

But it changes the end state:

- first-phase delivery is a single repo-oriented adapter
- it is not a reproduction of TrafficLLM's multi-task runtime routing model

### Sample Strategy for the Chosen Objective Order

Because the design prioritizes malicious recall and drift robustness, the training strategy should favor:

- high-weight malicious classes that are expensive to miss
- dedicated future-stage APT and concept-drift validation slices
- hard benign examples that commonly trigger false positives
- uncertain but risky examples that can responsibly train the model to emit `Suspicious`

This keeps the model aligned with the repo's safety posture.

## Project-Side Runtime Design

The project runtime should be treated as part of the detector, not as a passive shell.

### Service Responsibilities

In phase one, `central-edge-model-service` should become the stable runtime boundary between model artifacts and the rest of the project. It should:

- load base model plus default adapter
- expose the existing OpenAI-compatible endpoint shape
- prevent silent fallback from adapter to base model when the optimized path is expected
- support local comparison runs cleanly

### Risk-First Interpretation

The design upgrades the interpretation model from "one-shot final label" to "risk-first classification semantics."

Conceptually:

- first determine whether the flow should remain safely `Normal`
- then resolve to a more specific risk label when supported
- otherwise fall back to `Suspicious` rather than laundering uncertainty into `Normal`

This does not require a separate second model in the first phase. It requires the runtime and prompts to use a safer interpretation of the single contract response.

### `Suspicious` as a Strategy Label

`Suspicious` is not a failure state in this design. It is a deliberate operating state used to:

- absorb uncertain but risky traffic
- support recall-first safety behavior
- feed hard-case recovery and later retraining

### Guardrails as a Tunable Policy Layer

The current guardrails are directionally correct but too static for a serious optimization loop.

The first phase should therefore treat guardrails as a configurable policy surface, including:

- thresholds for overturning low-confidence `Normal`
- thresholds for disagreement with SVM confidence
- policy rules for which traffic patterns should bias toward `Suspicious`
- stricter protection on sensitive labels when justified

The design goal is not to remove guardrails, but to make them calibratable alongside the model.

### Prompt Alignment

Prompts are part of the runtime design surface. The phase-one runtime must:

- stay structurally close to the format used in training
- require JSON-only output
- emphasize that unsupported certainty should not become `Normal`
- encourage concise, high-value `evidence_signals`

Prompt mismatch between training and inference is treated as a first-order design bug.

## Local Evaluation and Validation Design

The first phase needs a meaningful local evaluation ladder rather than a single "did it run" check.

### Validation Layers

The design uses four local validation layers:

1. data validation
   - verify parsing, label mapping, and contract-target sample construction

2. training validation
   - verify smoke training and small-run adapter artifact generation

3. offline evaluation
   - evaluate on structured local test splits with recorded metrics

4. service validation
   - verify that the local runtime loads the adapter and emits contract-valid JSON

### Comparison Matrix

At minimum, the local design should preserve these comparison states:

- `baseline-0`
  - base model, no adapter

- `baseline-1`
  - adapter plus minimal runtime integration

- `opt-1`
  - adapter plus prompt alignment improvements

- `opt-2`
  - adapter plus prompt alignment plus guardrail and threshold calibration

This matrix allows the team to separate gains caused by:

- the adapter itself
- prompt/runtime alignment
- project-side decision tuning

### Evaluation Views

The local test strategy should use at least these views:

- standard split for overall quality
- hard malicious split for false-negative sensitivity
- hard benign split for false-positive control
- drift and unseen split for robustness
- small fixed contract smoke set for runtime JSON verification

### Metrics

Metrics should be layered rather than collapsed.

Primary metrics:

- malicious recall
- drift and unseen subset recall

Overall metrics:

- macro F1
- per-label precision, recall, and F1

Constraint metrics:

- benign false positive rate
- `Suspicious` share
- guardrail override behavior, especially `Normal -> Suspicious`

Runtime metrics:

- contract JSON compliance rate
- adapter load success
- local inference success rate
- basic latency envelope for local requests

### Hard Gate Plus Comparative Gain

The first-phase local gate is not just functional completion.

Hard gate:

- adapter artifact is produced reproducibly
- offline metrics are generated successfully
- local service loads the adapter
- runtime JSON is contract-compliant

Comparative gain requirement:

- at least one optimized configuration must outperform the baseline on the primary objective
- drift and unseen performance must not materially regress
- any false-positive rise must be explainable and bounded

## Delivery Phases

### Phase 1: Local Minimum Closed Loop

Deliver:

- dataset mapping and reconstruction design
- local training setup
- offline evaluation result format
- local adapter runtime path
- baseline versus optimized local comparison

### Phase 2: Local Cooperative Tuning

Use the local loop to:

- compare the baseline and optimized variants
- tune weights, prompts, and guardrails using hard-case outcomes
- identify whether improvements come from the model, the runtime, or both

### Phase 3: Cloud-Scale Validation

Only after local success:

- move the same logic to ModelScope full-data training
- preserve the same mapping rules, split semantics, metric outputs, and runtime assumptions
- validate whether local gains survive scale-up

### Future Expansion

Intentionally deferred beyond the first phase:

- hard-case feedback loops
- suspicious-sample pools
- periodic adapter refresh cycles
- multi-version adapter comparison and rollback
- deeper staged decision systems

## Cloud Entry Gate

The design includes a strict gate before cloud-scale work begins. The team should not advance to full ModelScope validation until local work demonstrates:

- stable adapter production
- stable contract-valid runtime output
- clear primary-objective improvement over the baseline
- no meaningful drift and unseen regression
- bounded and explainable false-positive behavior

## Risks and Mitigations

### Risk 1: Over-conservative mapping collapses too much into `Suspicious`

Mitigation:

- track `Suspicious` share explicitly
- use hard benign splits to detect lazy conservatism
- compare against baseline and optimized runs rather than accepting safety inflation blindly

### Risk 2: Adapter gains disappear at runtime

Mitigation:

- align training and runtime prompt structure
- validate runtime JSON contract directly
- compare adapter-only and adapter-plus-runtime-tuning variants

### Risk 3: Good aggregate scores hide bad malicious recall

Mitigation:

- keep malicious recall and drift recall as first-class metrics
- require per-label reporting
- do not accept macro-style averages as the only success signal

### Risk 4: The project runtime remains harder to calibrate than the model

Mitigation:

- expose guardrail thresholds and adapter behavior as configuration-owned surfaces
- keep runtime improvements small, explicit, and directly tied to detection quality

## Non-Goals

The first phase does not attempt to:

- redesign the full `edge-agent` architecture
- implement long-horizon MLOps workflows
- fully reproduce the original TrafficLLM multi-task research stack
- optimize for lowest false positives at the expense of recall
- add unrelated refactors or speculative infrastructure

## Final Design Summary

This design treats improved detection quality as a system problem rather than a model-only problem. It uses TrafficLLM-derived data and training ideas, but deliberately reshapes them around this repo's classification contract, runtime guardrails, and safety posture. The first phase remains grounded: one adapter, one local training loop, one local runtime path, and one structured evaluation framework that can prove whether the combined optimization is actually better.

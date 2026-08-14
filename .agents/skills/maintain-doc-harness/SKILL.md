---
name: maintain-doc-harness
description: Maintain Tanwei's agent-facing documentation system. Use when auditing, deleting, slimming, moving, reconciling, indexing, exceptionally archiving, or validating AGENTS.md, docs/, execution plans, roadmaps, documentation contracts, compatibility paths, or generated snapshots; also use when closing a development phase or changing documentation governance.
---

# Maintain Tanwei Agent Docs

Treat documentation as decision infrastructure for agents. The objective is not to preserve prose or narrate project history; it is to minimize the context needed to choose the correct next action without losing current truth, constraints, evidence, debt, or global direction.

## Read before editing

Read completely:

1. repository `AGENTS.md`;
2. `docs/harness/documentation-system.md`;
3. `docs/harness/doc-gardening.md`;
4. `docs/exec-plans/README.md` and `docs/exec-plans/active-plan.md`;
5. Current Truth documents affected by the task.

Also read:

- `docs/harness/delivery-lifecycle.md` for Roadmap, phase closure, handoff, or Validation work;
- [maintenance playbook](references/maintenance-playbook.md) for broad deletion, relocation, authority conflict, or repository-wide slimming.

Do not preload unrelated plans or historical material.

## Governing test

For every document, section, table, and sentence ask:

> What decision, constraint, evidence judgment, or next action changes after an agent reads this?

If the answer is none, remove it. In particular, prose such as “completed”, “implemented”, “passed”, a finished-task checklist, or a retrospective sequence has no default-context value once its durable consequences exist elsewhere.

Retain only information that serves at least one live function:

- defines current product, architecture, contract, or operation;
- constrains an agent's allowed action;
- points to the one authorized next action;
- records unresolved debt, risk, or evidence limitation;
- preserves a global development dependency needed to reason about future work;
- is immutable evidence referenced by a runtime/package/audit contract.

Git history is the default historical store. Do not create an archive copy merely because a document once mattered.

## Authority boundaries

- `docs/product`, `docs/architecture`, `docs/contracts`, `docs/operations`: Current Truth.
- `docs/exec-plans/active-plan.md`: current authorization pointer, never a second plan.
- `docs/exec-plans/master-roadmap.md`: global phase/dependency map, not a completion diary.
- `docs/exec-plans/tech-debt.md`: open obligations only.
- active research/spec/validation artifacts: temporary working state.
- `.zread/wiki`, competition material, generated snapshots, and Git history: non-authoritative unless explicitly promoted.

One durable fact has one owner. Other documents may link to it or state only the local consequence.

Editing docs cannot make code behavior true. When implementation, tests, and Current Truth disagree, classify the mismatch before changing the owner.

## Workflow

### 1. Establish the maintenance boundary

Record scope, allowed mutations, explicit exclusions, and required validation. Inspect `git status --short` and preserve unrelated worktree changes.

Choose one mode:

- **report** when asked only to audit or when evidence/ownership is unresolved;
- **plan** when a material policy choice still needs authorization;
- **edit** when the user authorized maintenance and truth ownership is clear.

### 2. Inventory decision value

For each in-scope artifact identify:

```text
path | authority class | live question | unique action-relevant facts
inbound references | evidence dependency | context cost | action
```

Allowed actions are `keep`, `correct`, `slim`, `merge`, `move`, `link`, `promote`, `delete`, and `protect`. `Archive` is exceptional and requires a non-Git audit or external-consumer need.

Search inbound references before move or deletion. With `.codegraph/` present, use CodeGraph before broad code reading when implementation evidence is needed.

### 3. Reconcile before slimming

For each disputed claim determine:

1. the exact claim and its authority owner;
2. what code, schema, tests, and configuration demonstrate now;
3. whether the mismatch is documentation drift, implementation defect, migration gap, undocumented behavior, or evidence gap;
4. the single location that should own the result.

Do not convert target intent into Current Truth or copied validation prose into present evidence.

### 4. Collapse closed phases

When a phase no longer controls active work:

1. promote verified present behavior to Current Truth;
2. move unresolved obligations to `tech-debt.md`;
3. preserve only dependency-level global direction in `master-roadmap.md`;
4. retain immutable evidence only when another live contract references it;
5. update `active-plan.md` to the next authorization boundary;
6. delete closed research notes, development specs, validation narratives, duplicate milestone roadmaps, checklists, and completion summaries.

Do not replace deleted process documents with an archive directory or a list saying they were completed. Git already answers the historical question.

### 5. Apply the deletion gate

Delete when all are true:

- no unique live fact remains, or it was promoted to its owner;
- no live contract requires the file as immutable evidence;
- inbound links, indexes, tests, prompts, and tooling were updated;
- dirty-worktree ownership was checked;
- targeted validation can detect broken paths.

Keep or slim only when the file still changes agent behavior. “Might be useful later” is not sufficient.

### 6. Edit by owner

- Keep `AGENTS.md` as a short route map and hard-constraint surface.
- Put present promises and boundaries in Current Truth, not execution plans.
- Keep indexes navigational; do not repeat state or summaries.
- Keep roadmaps at dependency and gate level; omit task-by-task completion narration.
- Keep active plans limited to authorization, boundary, blocker, and next gate.
- Keep debt limited to unresolved obligations and closure evidence.
- Remove motivational prose, generic background, copied status, stale metrics, and topology derivable from source.

Use `apply_patch` for repository edits. Do not modify product code unless separately authorized.

### 7. Validate

After structural maintenance run at minimum:

```powershell
python -m pytest tests/test_harness_contracts.py -q
git diff --check
```

Also verify:

- no inbound references target deleted paths;
- changed entry paths are reachable;
- completion/status prose has not been reintroduced into default agent context;
- the resulting document surface contains one owner per durable fact;
- relevant contract/service tests when a factual contract changed.

For changes to this skill, run the skill validator described by `skill-creator` and perform one fresh-context forward test when practical.

## Handoff

Lead with the resulting authority model, not a maintenance diary. Report:

- what agent-facing surface now remains;
- deleted or promoted information that materially affects navigation;
- unresolved truth/evidence risks;
- exact validation commands and results.

Do not manufacture a “completed work” section whose only purpose is to restate the diff.

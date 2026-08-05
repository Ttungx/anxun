---
name: maintain-doc-harness
description: Maintain Tanwei's repository documentation harness. Use when auditing, correcting, deleting, moving, merging, splitting, slimming, indexing, archiving, or validating AGENTS.md, docs/, .zread/wiki, compatibility indexes, execution plans, documentation contracts, or cross-document truth; also use when project behavior, architecture, contracts, roadmaps, or harness-engineering research requires documentation-system updates.
---

# Maintain Tanwei Doc Harness

Maintain documentation as executable project infrastructure. Optimize for correct truth, fast agent navigation, bounded context, recoverable work, and mechanical validation. Do not optimize for document count or polished prose.

## Mandatory reading

Before editing, read completely:

1. repository `AGENTS.md`;
2. `docs/harness/documentation-system.md`;
3. `docs/harness/doc-gardening.md`;
4. `docs/exec-plans/README.md` and `docs/exec-plans/active-plan.md`;
5. Current Truth documents related to task.

For lifecycle, Roadmap, JIT Research, Development Spec, handoff, or Validation work, also read `docs/harness/delivery-lifecycle.md`.

Read [maintenance playbook](references/maintenance-playbook.md) completely when task includes repository-wide audit, deletion, relocation, truth conflict, slimming, lifecycle changes, or more than three documents. For a single obvious link or typo fix, keep context smaller.

## Non-negotiable boundaries

- Treat `docs/product`, `docs/architecture`, `docs/contracts`, and `docs/operations` as Current Truth within their declared responsibilities.
- Treat `docs/exec-plans` as target, authorization, progress, evidence, and debt—not implemented behavior.
- Treat `.zread/wiki`, competition material, archives, and compatibility indexes as snapshots or history unless explicitly promoted.
- Never make code behavior true by editing docs alone. If code, tests, and Current Truth disagree, record conflict and determine intended contract from evidence.
- Never make docs agree by copying one statement into every file. Choose one owner; replace duplicates with links or scoped summaries.
- Preserve unrelated dirty-worktree changes. Do not delete, overwrite, or revert user content without identifying ownership and unique information.
- Do not modify product code merely to make documentation tests pass unless user separately authorizes product behavior change.
- Use `apply_patch` for repository file edits. Use CodeGraph before broad code reading when code evidence is required and `.codegraph/` exists.

## Operating modes and mutation gate

Choose one mode before reading deeply:

- **Report-only**: inspect and return findings; default for deletion, relocation, unresolved truth conflict, or user-owned dirty files.
- **Plan**: return a bounded mutation plan; use when evidence is sufficient but authorization or sequencing is not.
- **Edit**: make the smallest authorized change and validate it.

Do not enter **Edit** mode until all are true:

- artifact class and truth owner are known;
- relevant dirty-worktree ownership is understood;
- inbound references and tool/test references were searched;
- every disputed claim has an evidence source and mismatch class;
- no unresolved status or Current Truth/Accepted Target contradiction remains;
- validation commands and failure handling are named.

If any condition fails, stay in **Report-only** or **Plan** mode and mark the item `NEEDS-EVIDENCE`. Do not repair a contradiction by choosing the more convenient document.

## Workflow

### 1. Frame maintenance decision

Write working statement containing:

```text
scope:
reason:
authoritative questions:
allowed mutations:
validation required:
explicit exclusions:
```

Classify request:

- **Local correction**: typo, link, command, small drift.
- **Truth reconciliation**: docs disagree with implementation, tests, or each other.
- **Structural gardening**: split, merge, move, index, archive, delete, slim.
- **Lifecycle maintenance**: Roadmap, Milestone, Spec, Validation, status, handoff.
- **Harness evolution**: authority rules, tests, automation, or research-derived process change.

Do not create Roadmap/Spec for ordinary documentation gardening. Use existing active work pointer when task is bounded.

### 2. Establish evidence before judgment

Inspect in this order:

1. `git status --short`; identify pre-existing edits and untracked files.
2. Entry paths and inbound references from `AGENTS.md`, root/docs indexes, and exec-plan index.
3. Relevant Current Truth and contracts.
4. Relevant tests, schema, configuration, or runtime evidence.
5. Target decisions and active execution artifacts.
6. Historical material only when needed to recover rationale.

For code facts, query CodeGraph first, then read minimum required source. Do not read large code areas for prose-only cleanup.

Use current date, commit history, or recent modification time only as clues. They do not prove correctness.

Create an evidence snapshot before making status claims:

```text
revision (git rev-parse HEAD):
worktree state:
pre-existing dirty in scope:
changed paths before/after:
scope:
observed_at:
sources read:
commands actually run:
commands not run:
```

Treat validation numbers, approval statements, and status labels copied from another document as historical evidence until checked against the current revision and the owning artifact. A file timestamp is not proof of correctness. User or chat approval can authorize a target, but cannot prove implementation.

### 3. Build document inventory

For every in-scope file, record mentally or in working notes:

```text
path | audience | artifact class | question answered | truth owner
inbound links | unique facts | evidence | status | problem | proposed action
```

Assign exactly one primary action:

- keep;
- correct;
- slim;
- split;
- merge;
- move;
- redirect/index;
- archive;
- delete;
- promote to Current Truth;
- demote to target/history;
- add mechanical protection.

If artifact class or truth owner cannot be determined, pause mutation and report ambiguity. Do not guess from title.

### 4. Reconcile truth

For each disputed statement, answer:

1. What exact claim conflicts?
2. Which document owns this kind of claim?
3. What do code/config/schema/tests currently demonstrate?
4. What does project explicitly promise?
5. Is difference a defect, future target, stale text, or undocumented implementation?
6. Which single location should define corrected claim?
7. Which tests or links prevent recurrence?

Resolve factual conflict before rewriting style. If evidence remains insufficient, retain uncertainty explicitly and create evidence debt; do not fabricate certainty.

Apply a status contradiction check before choosing an action:

- `Current Truth` describes verified present behavior.
- `Accepted Target` describes an accepted destination, not present behavior.
- `Execution` describes authorization, progress, evidence, or debt.
- A migration claim must state `current -> target -> owner/next gate`.

When frontmatter and narrative prose disagree, use the owning artifact's frontmatter and the authoritative index for status; treat the prose as stale until verified.

If linked frontmatter, active pointer, roadmap, spec, or validation record disagree, stop mutation. Verify the owning artifact, classify the mismatch as implementation defect, documentation drift, migration gap, undocumented behavior, or evidence gap, then repair only the responsible owner.

### 5. Choose smallest structural action

- **Correct** when file has right responsibility but wrong claim.
- **Slim** when purpose is valid but content duplicates another truth, contains history, or front-loads rarely needed context.
- **Split** only when file answers multiple independent questions or different audiences need different loading paths.
- **Merge** when several small files share same owner and question; preserve stable inbound paths through short compatibility indexes when required.
- **Move** when content is valid but artifact class/directory is wrong.
- **Archive** when audit/rationale value remains but file must leave default context.
- **Delete** only after deletion gate below passes.
- **Add index** only when it improves reachability; index must not become another truth source.

Line thresholds are drift signals, not goals. Never split prose mechanically to satisfy line count.

### 6. Apply deletion gate

Delete only when all are true:

- file has no unique still-valid fact, or unique fact was deliberately promoted elsewhere;
- file is stale, superseded, accidental, or has no remaining audience;
- all inbound links and tool references are found and updated;
- compatibility need was checked;
- dirty-worktree ownership was checked;
- deletion does not erase accepted rationale, validation evidence, user-facing snapshot, or required audit history;
- targeted validation can detect resulting broken paths.

If any condition fails, prefer slim index, archive, or explicit supersession.

### 7. Edit by responsibility

- Keep `AGENTS.md` short: positioning, route map, hard constraints, primary validation only.
- Put product promises/non-goals in `docs/product`.
- Put responsibilities, flows, trust boundaries, degradation in `docs/architecture`.
- Put API/data/state-machine obligations in `docs/contracts` and protect with schema/types/tests.
- Put commands, deployment, rollback, verification in `docs/operations`.
- Put collaboration rules in `docs/harness`.
- Put future sequencing, active state, research, specs, validation, debt in `docs/exec-plans`.
- Keep compatibility paths short and link-only.
- Preserve `.zread/wiki` as user-oriented snapshot unless user requests regeneration; never silently promote it to engineering truth.
- In an exec-plan or decision record, mark target capabilities as target/future; do not describe them as current, implemented, available, or deployed without Current Truth and implementation evidence.

Use direct language. Remove generic claims, motivational prose, repeated background, stale KPI, invented certainty, code topology that CodeGraph can derive, and examples that do not protect a contract.

### 8. Update mechanical protection

When changing a durable rule, ask whether it can be guarded by:

- documentation contract test;
- local-link check;
- frontmatter/type-status validation;
- schema or generated type;
- dependency/import policy;
- service contract test;
- verification script coverage.

Tests must protect stable structure or contract, not temporary wording. Do not bind service tests to Roadmap prose or current project-management keywords.

### 9. Validate proportionally

Minimum after any structural change:

```powershell
python -m pytest tests/test_harness_contracts.py -q
git diff --check
```

Also:

- inspect `git diff -- <changed paths>`;
- verify local links for changed entry paths;
- run affected contract/service tests when factual contract changed;
- run `./scripts/test.ps1` for broad, cross-service, entrypoint, or release-facing changes when feasible;
- state exact failures and distinguish new regressions from pre-existing debt.

Use this validation ladder in reports:

- **Static inspection**: source was read; no command result was produced.
- **Targeted validation**: named focused command passed or failed at the recorded revision.
- **Full validation**: required entrypoint completed, including known failure behavior.

Validation numbers are run snapshots. Bind them to command, date, revision, and evidence scope (`current` or `historical`). Never inherit a historical test count or "passed" statement from a plan as current proof. A pointer should link to the validation record instead of silently reusing old counts. Do not claim full validation when only targeted checks passed.

### 10. Leave recoverable state

Final handoff must state:

- authoritative outcome;
- files created, changed, moved, archived, or deleted;
- truth conflicts resolved and unresolved;
- mechanical guards added or changed;
- exact validation commands and results;
- untracked files that must be included in eventual commit;
- remaining debt and next authorized step.

Do not stage, commit, or push unless user requests it.

Use this compact report shape for non-trivial maintenance:

```text
Snapshot
- revision / worktree state / dirty ownership / observed_at

Outcome
- authoritative owner and primary action per file

Findings
- exact claim, source refs, mismatch class, confidence/uncertainty

Protection
- tests, link checks, schema/type guards, or explicit reason none applies

Validation
- commands actually run, result, date/revision, evidence scope, omitted checks, residual risk

Delivery
- files changed and remaining debt
```

## Harness research changes

Do not continuously redesign harness from fresh web opinions. Research only when existing rules cannot decide issue, tool/model behavior changed materially, or user explicitly requests new harness research.

When research is needed:

1. define decision and stop condition;
2. prefer official primary sources and inspect actual pages;
3. separate facts, source inference, and project decision;
4. compare benefit against token, maintenance, migration, and overfitting cost;
5. update one authoritative harness document and corresponding tests;
6. record unresolved assumptions as evidence debt.

Enterprise examples are evidence, not doctrine. Favor mechanisms that solve observed Tanwei failures.

## Failure conditions

Stop and report rather than proceed when:

- deletion or relocation could destroy unique user work;
- current behavior and promised contract conflict but intended direction is unknowable;
- requested docs change silently authorizes product/code behavior change;
- active execution artifacts conflict and no Lead decision exists;
- required external evidence or referenced file is unavailable;
- repository-wide rewrite would exceed request scope.

Never report success based only on cleaner prose, fewer lines, checkbox completion, or agent confidence.

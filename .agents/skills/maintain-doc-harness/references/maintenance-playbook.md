# Agent-document Maintenance Playbook

Use this reference for broad deletion, relocation, lifecycle collapse, and authority conflicts. It supplements the skill; repository docs, code, contracts, and tests remain the evidence.

## 1. Decision-utility audit

Evaluate each artifact against this matrix:

| Dimension | Question | Failure signal |
|---|---|---|
| Action | What agent decision changes? | completion narration, generic summary |
| Authority | Is this the unique owner? | copied fact or target stated as current |
| Evidence | Can the claim be checked? | inherited test count, unsupported certainty |
| Reachability | Is it loaded only when needed? | orphan or giant default entry |
| Dependency | Does future work need this relationship? | phase detail mistaken for global roadmap |
| Context cost | Is every section worth its tokens? | history, motivation, repeated background |
| Recovery | Would deletion lose live truth/debt/audit evidence? | unique contract or unresolved risk |
| Protection | Can drift be detected mechanically? | prose-only hard boundary |

Classify the result as:

```text
KEEP | CORRECT | SLIM | MERGE | MOVE | LINK | PROMOTE | DELETE | PROTECT | NEEDS-EVIDENCE
```

Document size and age are clues, not decisions. The decisive question is live utility per token.

## 2. Action selection

| Condition | Action |
|---|---|
| Correct owner, stale claim | correct in place and guard it |
| Same fact in several files | retain owner; delete copies or replace with a link |
| Current behavior exists only in a plan | verify and promote to Current Truth |
| Future target appears in Current Truth | move to roadmap/decision/debt |
| Closed phase prose has no live consequence | delete |
| Closed phase has unresolved obligation | move obligation to debt, then delete source |
| Global dependency survives phase closure | retain one terse roadmap row/gate |
| Runtime/package references exact evidence | keep minimal immutable evidence artifact |
| Historical rationale is only useful through blame/history | delete; rely on Git |
| External audit or stable consumer requires history | retain minimal evidence/compatibility artifact |
| Source/schema can derive the detail | link/query source instead of maintaining prose |

Do not preserve a file simply because it is accurate. Accurate but non-actionable text still consumes context.

## 3. Truth-conflict algorithm

Apply to each claim independently:

```text
extract claim
-> identify authority owner
-> inspect code/schema/config/tests
-> compare accepted target
-> classify mismatch
-> repair one owner
-> update local consequences/links
-> add a guard when stable
-> validate
```

Mismatch classes:

- **documentation drift**: implementation and accepted contract agree; owner doc is stale;
- **implementation defect**: code violates accepted current contract;
- **migration gap**: current and accepted target intentionally differ;
- **undocumented behavior**: implementation exists but acceptance is unclear;
- **evidence gap**: available evidence cannot settle the claim.

When uncertain, preserve the uncertainty as debt or a decision gate. Do not preserve all conflicting prose.

## 4. Closed-phase collapse

Use this sequence after a milestone stops controlling active work:

```text
verified present behavior -> product/architecture/contracts/operations
unresolved obligation     -> tech-debt.md
future dependency/gate    -> master-roadmap.md
next authorization        -> active-plan.md
live immutable evidence   -> minimal referenced evidence file
research/spec/checklists/status narrative -> delete
```

The collapse is invalid if any durable fact remains only in the file being deleted. Build a fact inventory first, then spot-check destinations.

Do not retain:

- “MS-x completed” paragraphs;
- lists of implemented files or commits;
- old acceptance checklists after consequences were promoted;
- duplicate roadmap documents for closed stages;
- validation prose whose only consumer was the closed milestone;
- archive copies recoverable from Git.

Retain validation evidence only if a current package, deployment, compliance, reproducibility, or audit contract names it. Slim it to identity, method, scope, limitations, and stable measurements.

## 5. Deletion and relocation protocol

Before deleting or moving:

1. read the entire candidate;
2. check `git status --short -- <path>`;
3. search path, filename, title, anchors, and distinctive terms;
4. list unique claims and assign each to owner, debt, roadmap, evidence, or invalidity;
5. inspect scripts, prompts, tests, manifests, and indexes—not only Markdown links;
6. update inbound references in the same change;
7. run link/harness checks and inspect the diff.

A compatibility file is justified only by a known live consumer. It should contain the replacement path and nothing else.

An archive is justified only when Git history cannot satisfy an identified audit or external-consumer requirement. “For reference” is not a requirement.

## 6. Slimming protocol

Label each section:

- `core`: changes a current decision;
- `on-demand`: valid but belongs behind a link;
- `duplicate`: owned elsewhere;
- `historical`: recoverable from Git;
- `unsupported`: lacks evidence or meaning;
- `generated`: derivable from source/tooling.

Keep `core`; move/link `on-demand`; delete the rest after preserving live obligations. Never slim away failure modes, trust boundaries, forbidden data, rollback constraints, exact commands, or evidence limitations that still affect action.

## 7. Entry-surface budgets

- `AGENTS.md`: route map, hard constraints, primary verification command.
- `docs/exec-plans/README.md`: current navigation only.
- `active-plan.md`: authorized next action and boundary only.
- `master-roadmap.md`: phases, dependencies, gates, retained direction.
- `tech-debt.md`: open debt only.
- Current Truth: present behavior and contract only.

An index must not summarize the documents it links unless the summary changes routing. Closed paths should disappear from indexes rather than acquire a completed marker.

## 8. Validation record

Report evidence at the level actually produced:

```text
static inspection: sources read, no command result
targeted: named focused checks at the current worktree/revision
full: repository entrypoint completed with known failure behavior
```

For structural maintenance record:

```text
deleted-path reference search:
entry-path reachability:
harness tests:
git diff --check:
skill validation (when applicable):
remaining evidence gaps:
```

The final response should explain the resulting authority surface and residual risks. The Git diff already records the maintenance sequence.

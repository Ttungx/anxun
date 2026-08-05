# Doc-harness Maintenance Playbook

Use this reference for broad audits and nontrivial structural decisions. It makes judgment explicit; project truth remains in repository docs, code, tests, and contracts.

## Contents

0. Snapshot and mutation gate
1. Authority classification
2. Audit matrix
3. Action decision table
4. Conflict algorithm
5. Deletion and relocation protocol
6. Slimming protocol
7. Lifecycle checks
8. Validation and report templates

## 0. Snapshot and mutation gate

Record before judgment:

```text
revision | worktree state | scope | observed_at
sources read | commands run | commands not run
```

Stay report-only when any of these is unresolved:

- artifact class or truth owner;
- dirty-worktree ownership;
- inbound path/tool/test references;
- Current Truth versus Accepted Target versus Execution status;
- current validation evidence;
- deletion, relocation, or promotion authorization.

Do not turn “document says passed” into current evidence. Re-run the command or label it historical/unverified. If two status sources disagree, repair the owner only after classifying the mismatch.

## 1. Authority classification

| Artifact | Primary question | May define | Must not claim |
|---|---|---|---|
| `AGENTS.md` | Where do agents start? | routes, hard constraints, primary validation | detailed architecture, long process, history |
| Product | Why and for whom? | users, problem, promise, success, non-goals | API shapes, unimplemented target as current |
| Architecture | How is current system divided? | responsibilities, boundaries, flows, degradation | implementation task list, historical debate |
| Contracts | What must cross boundaries? | API/data/state obligations, forbidden fields | roadmap sequencing, generic design prose |
| Operations | How is current system run and verified? | commands, environment, deployment, rollback | future deployment presented as available |
| Harness | How do agents/documents/workflows operate? | authority, lifecycle, maintenance, handoff | product facts owned elsewhere |
| Execution | What is authorized next and what happened? | roadmap, milestone, research, spec, validation, debt | current production truth before validation |
| Historical/user snapshot | What was shown or believed? | background, audit, user explanation | default engineering authority |

When one file spans multiple rows, split or demote secondary content to links.

## 2. Audit matrix

Check every in-scope file against all columns:

| Dimension | Question | Failure signal |
|---|---|---|
| Reachability | Can intended reader find it from correct entry? | orphan file, multiple competing indexes |
| Responsibility | Does file answer one primary question? | mixed product/architecture/plan/history |
| Authority | Is truth class explicit and correct? | target described as current, snapshot used as contract |
| Accuracy | Is claim supported by implementation/contract/evidence? | stale service role, invalid command, invented field |
| Uniqueness | Is another file defining same fact? | copied tables or constraints drifting independently |
| Context cost | Does default reader need this now? | giant entry file, full history in active path |
| Recoverability | Can next agent understand state and next step? | no status, evidence, owner, blocker, or pointer |
| Executability | Can durable rule be checked? | prose-only hard boundary |
| Freshness | Is status still live? | long-active plan, obsolete path, invalid example |
| Safety | Could maintenance erase user work or audit value? | dirty untracked file, accepted rationale only copy |

Audit result per item:

```text
PASS | CORRECT | SLIM | REHOME | ARCHIVE | DELETE | PROTECT | NEEDS-EVIDENCE
```

## 3. Action decision table

| Observed condition | Preferred action | Avoid |
|---|---|---|
| Correct owner, one stale fact | correct in place + test | whole-file rewrite |
| Same durable fact in several docs | retain owner, replace copies with links | synchronizing duplicate prose forever |
| Valid old path used externally | short compatibility index | deleting path immediately |
| Historical rationale still useful | archive or decision record | rewriting history as current truth |
| Future target in architecture truth | move to decision/exec plan | changing tense only |
| Current behavior only in plan | promote verified behavior to Current Truth | leaving plan as permanent contract |
| Generated/symbol detail in prose | replace with CodeGraph/schema/source pointer | manual topology encyclopedia |
| Huge file, single cohesive question | keep or improve navigation | arbitrary line-based split |
| Huge file, independent questions | split by question/audience | numbered fragments with no ownership |
| Small files, same owner/question | merge + update links | preserve ceremony for its own sake |
| Orphan with no valid unique content | delete after gate | archive everything indefinitely |
| Rule cannot be tested deterministically | keep concise + explicit review owner | brittle keyword test |

## 4. Conflict algorithm

Apply separately to every disputed claim:

```text
extract exact claim
-> classify owner domain
-> collect implementation evidence
-> collect promised-contract evidence
-> compare with accepted target
-> classify mismatch
-> choose correction owner
-> update references
-> add/adjust guard
-> validate
```

Mismatch classes:

- **Implementation defect**: code violates accepted current contract. Do not rewrite docs to excuse it.
- **Documentation drift**: code and tests consistently implement accepted behavior; Current Truth is stale.
- **Migration gap**: accepted target differs from current implementation; preserve both with explicit boundary and execution path.
- **Undocumented behavior**: implementation exists but acceptance is unclear. Do not promote without owner decision.
- **Evidence gap**: sources conflict or tests do not establish real behavior. Record uncertainty/debt.

For each conflict, also record migration shape when applicable:

```text
current -> accepted target -> owner -> next gate
```

An unqualified “current” in a target document is a review finding, not evidence of implementation.

## 5. Deletion and relocation protocol

Before deletion/move:

1. Read whole candidate file.
2. Check `git status --short -- <path>`.
3. Search filename, relative path, title, anchors, and distinctive terms.
4. List every unique claim and decide destination or invalidity.
5. Check whether external tooling expects stable path.
6. Choose delete, archive, or compatibility index.
7. Update inbound links in same change.
8. Run link and harness tests.
9. Report deletion explicitly.

Never infer “unused” from no Markdown links alone. Scripts, prompts, CI, and human bookmarks may depend on path.

For relocation:

- move content to correct authority owner;
- leave short compatibility index when path has established use;
- do not leave two complete copies;
- add replacement/supersession link;
- preserve decision and validation history.

## 6. Slimming protocol

Mark each section:

- **core**: needed to answer file's primary question;
- **reference**: valid but should be pulled only on demand;
- **duplicate**: owned elsewhere;
- **historical**: no longer current but may need archive;
- **unsupported**: no evidence or meaning;
- **generated**: better derived from code/schema/tool.

Then:

1. retain core;
2. move reference to appropriate file and link;
3. replace duplicate with link;
4. archive historical only when audit value exists;
5. delete unsupported filler;
6. replace generated detail with stable query/source pointer;
7. reread result as first-time agent and verify no missing prerequisites.

Do not remove necessary failure modes, trust boundaries, non-goals, migration constraints, exact commands, or validation evidence merely to reduce line count.

## 7. Lifecycle checks

### Active pointer

- `docs/exec-plans/active-plan.md` remains `type: pointer`, `status: active`.
- It points to current authorized work.
- It does not become second active Milestone.
- It distinguishes Current Truth from Accepted Target.

### Roadmap/Milestone

- Master Roadmap owns order and dependencies.
- At most one Milestone is active.
- Milestone defines one verifiable outcome, not broad aspiration.
- Blocked/superseded/validated states include condition or evidence link.

### Research

- Question affects current decision.
- Scope and stop condition are bounded.
- Primary sources were opened.
- Contradicting evidence and uncertainty remain visible.
- Research does not directly authorize implementation.

### Development Spec

- One active Milestone only.
- Baseline facts checked against current repository.
- Scope/non-goals, contracts, failure/degradation, migration, rollback, tests, documentation sync, and completion conditions are explicit.
- Status is approved before complex implementation.

### Validation

- Records actual commands, exits, observations, omitted checks, residual risks, worktree/revision state, truth promotion, and rollback readiness.
- Does not redefine acceptance after failure.
- Full-green claim matches actual full entrypoint result.

## 8. Validation and report templates

### Validation record

```text
command:
scope:
exit/result:
observed evidence:
not run:
pre-existing failure:
new regression:
residual risk:
```

Validation claims use three levels:

- `static-inspection`: files were read; no command was run;
- `targeted`: named focused checks ran at a recorded revision;
- `full`: required entrypoint completed, including known failure handling.

Historical counts, approval notes, timestamps, and copied status labels must be marked historical until rechecked against the current revision.

### Final maintenance report

```text
Outcome
- authoritative model after change

Mutations
- created
- updated
- moved/archived/deleted

Truth reconciliation
- conflicts resolved
- conflicts still open

Mechanical protection
- checks added/changed

Validation
- exact commands and results

Delivery state
- untracked files
- remaining debt
- next authorized step
```

### Quality rejection checklist

Reject change if any is true:

- prose is cleaner but facts were never checked;
- future plan is written as current behavior;
- same constraint now exists in more places;
- deletion removed only copy of rationale/evidence;
- compatibility index became a second truth document;
- tests lock temporary wording instead of stable rule;
- Roadmap/Spec was created without need or authorization;
- all-green claim hides skipped or failed checks;
- agent rewrote unrelated dirty work;
- new document has no inbound route, owner, or lifecycle.
- mutation happened while a status contradiction remained unresolved;
- target language was presented as current behavior without evidence;
- historical validation numbers were reported as current;
- report contains multiple primary actions for one artifact;
- report omits worktree ownership or commands not run.

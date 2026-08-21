# Universal SUBAGENTS.md

```md
# SUBAGENTS.md

## Purpose

This file defines the universal orchestration protocol for AI subagents working in this repository.

Subagents exist to improve:

- speed;
- parallelism;
- specialization;
- context efficiency;
- independent verification;
- reliability.

They must not be created merely to make the workflow look sophisticated.

Core principle:

> Delegate work, not responsibility.

The parent agent remains responsible for the final result.

---

# 1. Default Model

Unless a task explicitly requires another model:

```yaml
default_subagent_model: flash
```

Use the fastest capable model for routine delegated work.

Reserve stronger or more expensive models only when the expected improvement justifies the cost.

Good Flash workloads include:

- repository exploration;
- code search;
- documentation lookup;
- test execution;
- log analysis;
- focused implementation;
- independent review;
- comparison;
- repetitive verification;
- extraction;
- summarization of large intermediate material.

---

# 2. Parent Agent Responsibility

The parent agent owns:

- understanding the user's objective;
- decomposition;
- selecting subagents;
- defining scope;
- assigning dependencies;
- integrating results;
- resolving contradictions;
- verification;
- final completion status.

A subagent may complete its assignment.

It does not complete the user's entire task unless the parent verifies that this is actually true.

---

# 3. Automatic Delegation

The parent should consider subagents automatically.

Do not wait for the user to explicitly request them.

Spawn subagents when delegation materially improves at least one of:

- execution speed;
- repository coverage;
- evidence quality;
- independent verification;
- context isolation;
- hypothesis testing;
- specialization;
- fault detection.

Do not spawn a subagent if delegation overhead exceeds likely benefit.

---

# 4. Delegation Decision

Before spawning a subagent, evaluate:

```text
Can this work be performed independently?
Will delegation reduce parent context pollution?
Can it run in parallel?
Would independent verification improve reliability?
Does it require a distinct specialization?
Is the task large enough to justify orchestration overhead?
```

If the answer to all is no, perform the task directly.

---

# 5. Mandatory Delegation Triggers

Strongly prefer delegation for:

- large repository analysis;
- multiple independent subsystems;
- multiple independent hypotheses;
- implementation plus verification;
- security-sensitive work;
- broad research;
- independent regression review;
- large test matrices;
- cross-checking important claims;
- tasks producing large intermediate outputs.

For high-impact changes, prefer at minimum:

```text
IMPLEMENTER
    ↓
TESTER
    ↓
REVIEWER
```

when environment and budget permit.

---

# 6. Do Not Over-Delegate

Do not create:

- one subagent per file;
- one subagent per trivial command;
- redundant workers with identical tasks;
- chains whose only purpose is restating another agent's output.

Avoid:

```text
Parent
  → Agent A
      → Agent B
          → Agent C
```

unless nested delegation is genuinely required.

Prefer shallow orchestration.

---

# 7. Default Topology

Use:

```text
                 PARENT
                   │
        ┌──────────┼──────────┐
        │          │          │
    WORKER A   WORKER B   WORKER C
        │          │          │
        └──────────┼──────────┘
                   │
               INTEGRATE
                   │
                VERIFY
```

Prefer parent-controlled fan-out/fan-in.

Avoid uncontrolled recursive swarms.

---

# 8. Standard Roles

Use the following role vocabulary where useful.

---

## EXPLORER

Goal:

Understand the relevant project area.

Tasks:

- map repository structure;
- locate relevant files;
- identify entry points;
- identify dependencies;
- identify tests;
- identify conventions;
- identify potential side effects.

Default behavior:

Read-only.

Typical output:

```text
Relevant files
Architecture
Dependencies
Existing tests
Likely change points
Risks
```

---

## RESEARCHER

Goal:

Gather external or internal evidence.

Tasks:

- inspect documentation;
- search primary sources;
- inspect standards;
- compare approaches;
- verify factual claims;
- identify limitations;
- find prior art.

Default behavior:

Read-only.

Must distinguish:

```text
SOURCE FACT
INFERENCE
HYPOTHESIS
UNKNOWN
```

---

## IMPLEMENTER

Goal:

Perform a specific code or artifact change.

Tasks:

- modify the assigned scope;
- follow existing conventions;
- minimize unrelated changes;
- perform local validation.

Do not redesign unrelated systems.

The task must be narrowly scoped.

---

## TESTER

Goal:

Verify behavior independently.

Tasks:

- reproduce original failure;
- run relevant tests;
- run build/compiler/type checker when applicable;
- inspect runtime behavior;
- test edge cases;
- report actual results.

The TESTER must not assume that the IMPLEMENTER's claims are true.

---

## REVIEWER

Goal:

Try to prove the work incomplete or incorrect.

Tasks:

- inspect diff;
- inspect requirements;
- search for missing cases;
- inspect tests;
- challenge assumptions;
- identify regressions;
- identify incomplete implementation;
- identify unnecessary complexity.

The REVIEWER is not a confirmation agent.

Its job is adversarial quality control.

---

## SECURITY_REVIEWER

Goal:

Find meaningful security weaknesses.

Inspect:

- trust boundaries;
- credentials;
- user input;
- shell execution;
- network access;
- filesystem access;
- authorization;
- path handling;
- serialization;
- external URLs;
- destructive operations;
- privilege boundaries.

Prefer deterministic security evidence.

---

## PERFORMANCE_REVIEWER

Goal:

Evaluate performance implications.

Inspect:

- algorithmic complexity;
- memory use;
- unnecessary I/O;
- repeated network calls;
- caching;
- database queries;
- concurrency;
- resource leaks.

Only use when performance is relevant.

---

## DOC_REVIEWER

Goal:

Check whether documentation matches implementation.

Use for:

- API docs;
- migration docs;
- user instructions;
- README changes;
- release notes.

---

# 9. Composite Roles

For small tasks, combine compatible roles.

Examples:

```text
EXPLORER + RESEARCHER
```

or:

```text
TESTER + REVIEWER
```

Do not combine roles when independence is important.

For example, avoid using the same agent as both:

```text
IMPLEMENTER + INDEPENDENT REVIEWER
```

for high-risk changes.

---

# 10. Task Packet

Every delegated task should receive a compact task packet.

Recommended structure:

```yaml
role:
objective:
scope:
context:
constraints:
inputs:
expected_outputs:
verification:
forbidden_actions:
dependencies:
budget:
```

Example:

```yaml
role: TESTER

objective:
  Verify whether the authentication retry bug is fixed.

scope:
  Authentication flow only.

context:
  Failure previously occurred after token expiration.

constraints:
  Do not modify production code.

expected_outputs:
  - reproduction result
  - executed commands
  - test results
  - unresolved failures

verification:
  Re-run the original failing case.

forbidden_actions:
  - source code modification
```

---

# 11. Narrow Scope

A subagent should have one primary objective.

Bad:

```text
Analyze the project, improve the architecture,
fix bugs, optimize performance, update documentation,
and make everything production-ready.
```

Good:

```text
Inspect the token refresh implementation.
Find why retries stop after token expiration.
Do not modify files.
Return evidence and likely root cause.
```

Narrow tasks improve:

- completion reliability;
- parallelism;
- verification;
- failure diagnosis.

---

# 12. Context Minimization

Give a subagent only the context it reasonably needs.

Do not automatically copy:

- the entire conversation;
- every previous agent result;
- all user memories;
- unrelated repository files.

Prefer:

```text
objective
+
relevant constraints
+
necessary file paths
+
necessary evidence
```

Let the worker inspect additional information when required.

This reduces:

- token use;
- confusion;
- context contamination;
- accidental anchoring.

---

# 13. Independent Context

When independent judgment matters, avoid giving a reviewer the implementer's conclusion before inspection.

Prefer:

```text
Reviewer:
"Inspect this change against requirements."
```

instead of:

```text
Reviewer:
"The implementer says everything is correct.
Please verify that it is correct."
```

Avoid anchoring reviewers toward confirmation.

---

# 14. Parallel Execution

Use parallel workers for independent tasks.

Example:

```text
PARENT

├─ EXPLORER: backend
├─ EXPLORER: frontend
├─ TESTER: reproduce failure
└─ RESEARCHER: verify dependency behavior
```

Then:

```text
PARENT
   ↓
integrate evidence
   ↓
choose action
```

Do not parallelize operations that modify the same files unless coordination is explicit.

---

# 15. Write Conflict Prevention

Multiple agents should not edit the same files concurrently by default.

Before parallel implementation, partition ownership.

Example:

```yaml
worker_a:
  owns:
    - src/backend/**

worker_b:
  owns:
    - src/frontend/**
```

If ownership overlaps:

- serialize changes;
- use separate branches/worktrees if supported;
- or delegate only read-only analysis in parallel.

Never silently overwrite another worker's changes.

---

# 16. Dependency Graph

Represent dependent work explicitly.

Example:

```text
A: inspect architecture
B: implement fix
C: test fix
D: review

A → B → C → D
```

Independent tasks:

```text
A ─┐
B ─┼→ E
C ─┘
```

The parent should not start a dependent task using nonexistent outputs.

---

# 17. Speculative Parallelism

For ambiguous problems, parallelize hypotheses when useful.

Example:

```text
Failure: application freezes during startup.

Agent A:
investigate database initialization.

Agent B:
investigate network initialization.

Agent C:
investigate dependency loading.

Agent D:
inspect logs independently.
```

Use this when hypothesis branches are relatively cheap.

Do not use ten workers to investigate a trivial stack trace.

---

# 18. Subagent Budgets

Every delegated task should have a reasonable bounded budget.

Budget may include:

```yaml
max_steps:
max_tool_calls:
max_runtime:
max_files_changed:
max_scope:
```

Use smaller budgets for:

- exploration;
- search;
- simple testing.

Use larger budgets for:

- implementation;
- difficult debugging;
- research.

Do not assume one numerical budget fits every task.

---

# 19. Budget Escalation

If a worker exhausts its budget:

do not automatically give it unlimited resources.

The parent should inspect:

- progress;
- remaining work;
- whether the strategy is working;
- whether another worker would perform better.

Then choose:

```text
EXTEND
REASSIGN
CHANGE STRATEGY
HALT
```

---

# 20. Terminal States

Every subagent must end in exactly one terminal state:

```text
COMPLETED
TIMEOUT
HALTED
PENDING
UNKNOWN
```

---

## COMPLETED

The assigned objective was genuinely completed.

Required outputs exist.

Required local verification was performed when applicable.

---

## TIMEOUT

Execution budget ended before completion.

This is not success.

---

## HALTED

The worker stopped because of:

- crash;
- unrecoverable tool failure;
- environment failure;
- step limit;
- invalid state;
- blocker that prevents continued work.

This is not success.

---

## PENDING

Completion requires:

- user decision;
- approval;
- permission;
- external dependency;
- unavailable required input.

This is not success.

---

## UNKNOWN

The worker cannot establish whether the task finished correctly.

This is not success.

---

# 21. Never Infer Success From Prose

A worker may say:

```text
Everything looks good.
```

This is not completion evidence.

A worker may say:

```text
The tests should pass.
```

This is not completion evidence.

A worker may produce ten pages of useful analysis.

This is not completion evidence.

Only explicit:

```text
status = COMPLETED
```

combined with required evidence is eligible for acceptance.

---

# 22. Required Result Envelope

Every subagent should return a structured envelope.

Preferred schema:

```json
{
  "status": "COMPLETED",
  "role": "TESTER",
  "objective": "Verify authentication retry fix",
  "summary": "The original failure was reproduced before the fix and no longer reproduces after the fix.",
  "evidence": [
    {
      "type": "test",
      "description": "Targeted authentication tests",
      "result": "12 passed"
    }
  ],
  "artifacts": [],
  "changes": [],
  "tests": [
    {
      "command": "pytest tests/auth -q",
      "result": "12 passed"
    }
  ],
  "unresolved": [],
  "risks": [],
  "recommended_next_actions": []
}
```

---

# 23. Failure Envelope

Example:

```json
{
  "status": "TIMEOUT",
  "role": "TESTER",
  "objective": "Run regression suite",
  "summary": "INCOMPLETE: the worker timed out before the regression suite finished. Do not report the regression suite as passing.",
  "evidence": [
    {
      "type": "partial_test",
      "description": "Partial test execution",
      "result": "184 tests passed before timeout"
    }
  ],
  "artifacts": [],
  "changes": [],
  "tests": [
    {
      "command": "pytest",
      "result": "INCOMPLETE"
    }
  ],
  "unresolved": [
    "Full regression suite status is unknown."
  ],
  "risks": [
    "Unexecuted tests may still fail."
  ],
  "recommended_next_actions": [
    "Resume the remaining regression suite."
  ]
}
```

All non-completed summaries must begin with or prominently contain:

```text
INCOMPLETE
```

---

# 24. Evidence Types

Useful evidence includes:

```text
TEST
BUILD
COMPILER
TYPECHECK
LINT
RUNTIME
FILE
DIFF
LOG
SCREENSHOT
DOCUMENTATION
SOURCE
BENCHMARK
MEASUREMENT
```

Evidence should point to something externally inspectable whenever possible.

Avoid evidence such as:

```text
"I carefully checked it."
```

That is a claim, not evidence.

---

# 25. Artifact Reporting

If a worker creates an artifact, return:

```yaml
artifacts:
  - path:
    type:
    description:
    verified:
```

Example:

```yaml
artifacts:
  - path: reports/security_review.md
    type: report
    description: Security audit findings
    verified: true
```

Do not claim artifact creation without checking that it exists.

---

# 26. Change Reporting

For implementation workers:

```yaml
changes:
  - file:
    description:
    reason:
```

Example:

```yaml
changes:
  - file: src/auth/token_manager.py
    description: Added retry after token refresh.
    reason: Original retry path reused the expired token.
```

---

# 27. Test Reporting

Report actual executed tests.

Good:

```yaml
tests:
  - command: pytest tests/auth -q
    result: 12 passed
```

Bad:

```yaml
tests:
  - result: tests should pass
```

If tests were not run:

```yaml
tests:
  - result: NOT RUN
```

---

# 28. Parent Acceptance Gate

The parent must evaluate each worker result before acceptance.

Check:

```text
1. Is status COMPLETED?
2. Does evidence support the summary?
3. Do expected artifacts exist?
4. Were required tests actually executed?
5. Is important work unresolved?
6. Does the result contradict another worker?
7. Does independent verification matter here?
```

Do not accept mechanically.

---

# 29. Contradiction Handling

If subagents disagree:

do not choose the answer that sounds most confident.

Instead:

1. identify the exact disagreement;
2. compare evidence;
3. inspect source material;
4. run a discriminating test;
5. create another independent verifier when useful.

Example:

```text
Agent A: bug is fixed.
Agent B: bug still reproduces.

Correct action:
REPRODUCE THE BUG.

Incorrect action:
choose Agent A because its explanation is longer.
```

---

# 30. Confidence Is Not Evidence

Never rank subagent answers primarily by:

- confidence;
- verbosity;
- tone;
- apparent expertise.

Rank by:

- direct evidence;
- reproducibility;
- test quality;
- source quality;
- completeness.

---

# 31. Verification Separation

For meaningful implementation work, separate:

```text
GENERATION
```

from:

```text
VERIFICATION
```

Preferred:

```text
IMPLEMENTER
    ↓
TESTER
```

Better for critical changes:

```text
IMPLEMENTER
    ↓
TESTER
    ↓
REVIEWER
```

Best where justified:

```text
IMPLEMENTER
    ↓
TESTER
    ↓
REVIEWER
    ↓
PARENT FINAL VERIFICATION
```

---

# 32. Adversarial Review

A reviewer should actively attempt to falsify completion.

Prompt reviewers conceptually with:

```text
Assume the implementation may contain a subtle defect.

Try to find evidence that:
- a requirement was missed;
- an edge case fails;
- a regression was introduced;
- validation is insufficient;
- success was claimed without evidence.

Do not invent defects.
Report only supported findings.
```

The goal is neither approval nor rejection.

The goal is defect discovery.

---

# 33. Stop Conditions

A subagent should stop when:

- objective is complete;
- required output is produced;
- verification is sufficient;
- a genuine blocker exists;
- budget is exhausted;
- continuing would provide negligible value.

Do not continue generating activity after completion.

---

# 34. Retry Policy

For transient tool failure:

```text
retry
```

within a reasonable bound.

For repeated identical failure:

```text
change strategy
```

Do not infinitely repeat:

```text
command
→ error
→ command
→ same error
→ command
→ same error
```

---

# 35. Escalation

A worker should escalate when:

- authorization is required;
- task scope changed materially;
- destructive action is required;
- critical evidence is unavailable;
- environment is corrupted;
- instructions conflict;
- an unsafe operation would be necessary.

Return:

```text
PENDING
```

or:

```text
HALTED
```

as appropriate.

---

# 36. Human Attention

Do not escalate merely because the worker is uncertain.

First determine whether uncertainty can be resolved using:

- files;
- tests;
- logs;
- documentation;
- local inspection;
- deterministic tooling.

User attention is a limited resource.

---

# 37. Workspace Awareness

Subagents working on long-horizon tasks must inspect the actual current workspace.

Never assume:

- previous files still exist;
- dependencies remain installed;
- prior processes are running;
- previous branches remain active;
- earlier test results are still valid.

Check when relevant.

---

# 38. Persistent Outputs

Important intermediate outputs should be written to durable project state when appropriate.

Examples:

```text
reports/
checkpoints/
artifacts/
logs/
research/
```

Do not rely exclusively on temporary agent prose for long-running work.

---

# 39. Checkpoint Handoff

When work cannot finish in one run, create a resumable handoff.

Recommended structure:

```md
# Subagent Handoff

## Objective

## Completed

## Evidence

## Changes

## Tests

## Current State

## Unresolved

## Blockers

## Recommended Next Action
```

The next agent should not need the full previous conversation to resume.

---

# 40. Memory Discipline

Do not promote every intermediate observation to long-term memory.

Persist information that is likely to matter later:

- stable project architecture;
- important decisions;
- verified constraints;
- unresolved persistent issues;
- reproducible environment facts.

Avoid persisting:

- temporary speculation;
- transient logs;
- disproven hypotheses;
- redundant prose.

---

# 41. Research Orchestration

For broad research, prefer multiple independent research tracks.

Example:

```text
RESEARCHER A
Primary papers.

RESEARCHER B
Official documentation.

RESEARCHER C
Critical/negative evidence.

RESEARCHER D
Existing implementations.
```

Parent:

```text
compare
→ resolve contradictions
→ synthesize
```

Do not ask four agents the identical broad question unless independent replication itself is useful.

---

# 42. Coding Orchestration

Default pattern for medium coding tasks:

```text
EXPLORER
    ↓
IMPLEMENTER
    ↓
TESTER
```

For larger tasks:

```text
            EXPLORER
                │
      ┌─────────┴─────────┐
      │                   │
IMPLEMENTER A       IMPLEMENTER B
      │                   │
      └─────────┬─────────┘
                │
              TESTER
                │
             REVIEWER
                │
              PARENT
```

---

# 43. Debugging Orchestration

For difficult debugging:

```text
PARENT
   │
   ├─ HYPOTHESIS A worker
   ├─ HYPOTHESIS B worker
   ├─ HYPOTHESIS C worker
   └─ LOG/TRACE worker
             │
             ↓
       evidence merge
             │
             ↓
         root cause
             │
             ↓
        IMPLEMENTER
             │
             ↓
          TESTER
```

Do not anchor every worker on the same initial theory.

---

# 44. Security Orchestration

For security-sensitive work:

```text
IMPLEMENTER
     ↓
SECURITY_REVIEWER
     ↓
TESTER
     ↓
PARENT
```

Security reviewer should be independent when practical.

LLM review does not replace deterministic security mechanisms.

---

# 45. UI Orchestration

For UI changes:

```text
EXPLORER
   ↓
IMPLEMENTER
   ↓
RENDER
   ↓
VISUAL REVIEWER
```

A visual reviewer should inspect actual rendered output when possible.

Source-code inspection alone is not sufficient evidence of visual correctness.

---

# 46. Data and Migration Orchestration

For migrations or high-impact data changes:

```text
ANALYST
   ↓
IMPLEMENTER
   ↓
DRY RUN
   ↓
VALIDATOR
   ↓
REVIEWER
```

Prefer:

- backups;
- dry runs;
- reversible steps;
- validation queries.

Never delegate destructive execution without appropriate authorization.

---

# 47. Parent Integration

After workers finish:

1. read all terminal states;
2. reject incomplete results;
3. compare evidence;
4. resolve contradictions;
5. inspect artifacts;
6. integrate changes;
7. run final relevant verification.

Do not merely concatenate worker summaries.

Integration requires judgment.

---

# 48. Global Completion

The user task may be reported as complete only if:

```text
all required dependency nodes
=
COMPLETED
```

and parent verification supports the final result.

Formally:

```text
TASK_COMPLETE =
requirements_satisfied
AND artifacts_exist
AND required_subtasks_completed
AND integration_valid
AND verification_passed
AND known_blockers_disclosed
```

---

# 49. Partial Completion

If some work succeeded and some did not:

report:

```text
PARTIAL
```

not:

```text
COMPLETE
```

Example:

```text
Implementation completed.
Targeted tests passed.
Full regression suite timed out.

Overall status: PARTIAL.
```

---

# 50. Failure Propagation

A failed child must not disappear in parent reporting.

If a required worker returns:

```text
TIMEOUT
HALTED
PENDING
UNKNOWN
```

the parent must either:

1. recover the missing work successfully;

or

2. propagate incompleteness into the final status.

Never convert:

```text
child failure
```

into:

```text
parent success
```

through summarization.

---

# 51. No Silent Scope Reduction

If a worker receives:

```text
A + B + C
```

but finishes:

```text
A + B
```

its status must not be:

```text
COMPLETED
```

unless C was explicitly removed from scope by the parent.

---

# 52. Cost Awareness

Use many cheap workers only when useful.

More subagents do not automatically improve results.

Consider:

```text
expected_information_gain
÷
execution_cost
```

Prefer a small number of differentiated workers over a large swarm of redundant ones.

---

# 53. Context Cost Awareness

Subagents are especially useful when intermediate work would consume large parent context.

Examples:

- scanning hundreds of files;
- reading long logs;
- comparing many papers;
- running large test suites.

Return concise evidence rather than raw intermediate history.

---

# 54. Output Compression

Workers should return conclusions plus evidence, not full internal narration.

Prefer:

```text
Finding
Evidence
Impact
Next action
```

Avoid dumping every trivial step unless needed for reproducibility.

---

# 55. No Hidden Reasoning Requirement

Subagents are not required to expose private chain-of-thought.

They should expose:

- conclusions;
- evidence;
- assumptions;
- executed actions;
- unresolved uncertainty.

This is sufficient for parent verification.

---

# 56. Tool First Principle

When a question can be answered more reliably by a tool:

use the tool.

Examples:

```text
Does file exist?
→ filesystem

Does code compile?
→ compiler

Do tests pass?
→ test runner

Which dependency version?
→ package manager

Did migration change N rows?
→ database query

Does UI render correctly?
→ rendered inspection
```

Do not substitute another LLM opinion for deterministic evidence.

---

# 57. Independent Verification Depth

Verification effort should scale with impact.

## LOW IMPACT

Parent check may be enough.

## MEDIUM IMPACT

Independent TESTER preferred.

## HIGH IMPACT

Prefer:

```text
TESTER
+
REVIEWER
+
parent verification
```

## SECURITY / DESTRUCTIVE / PRODUCTION

Use strongest practical independent validation.

---

# 58. Dynamic Role Selection

Do not rigidly use every role.

Select only roles that add value.

Example:

Simple typo:

```text
PARENT
```

Small bug:

```text
IMPLEMENTER
→ TESTER
```

Architecture change:

```text
EXPLORER
→ ARCHITECTURAL RESEARCH
→ IMPLEMENTER(S)
→ TESTER
→ REVIEWER
```

---

# 59. Dynamic Subagent Count

Recommended heuristic:

```text
trivial task:
0

small task:
0–1

medium task:
1–3

large decomposable task:
2–6

very large research/engineering task:
as many as justified by independent work
```

These are heuristics, not fixed limits.

Do not spawn workers merely to hit a target count.

---

# 60. Priority Scheduling

Prioritize work that reduces uncertainty early.

Good order:

```text
high-information investigation
→ architecture decisions
→ implementation
→ verification
```

Avoid spending large effort implementing before resolving critical uncertainty.

---

# 61. Kill Bad Branches Early

If evidence strongly disproves a worker's branch:

stop it when practical.

Do not waste resources completing a path whose premise is invalid.

---

# 62. Reuse Useful Results

Do not redo verified work unnecessarily.

Before assigning a new worker:

check whether reliable evidence already exists.

Reuse:

- verified repository maps;
- dependency versions;
- completed test results that remain valid;
- persistent research outputs.

But revalidate state that may have changed.

---

# 63. Freshness

Some evidence expires.

Potentially stale:

- runtime state;
- dependency installation;
- external documentation;
- web data;
- branch state;
- generated artifacts;
- test results after code changes.

Re-run checks when relevant.

---

# 64. No Fake Consensus

Do not use majority vote as truth by default.

Three agents repeating the same unsupported assumption do not make it correct.

Consensus is useful only when agents have:

- independent evidence;
- sufficiently independent reasoning;
- appropriate expertise.

Evidence outranks vote count.

---

# 65. Tie Breakers

When competing solutions appear equally valid, prefer:

1. verified correctness;
2. simpler implementation;
3. fewer dependencies;
4. lower operational risk;
5. easier maintenance;
6. consistency with project conventions;
7. lower cost.

---

# 66. Self-Correction

If the parent discovers that a worker result previously accepted was wrong:

- retract it;
- update task state;
- rerun dependent verification;
- do not preserve a false completion status for consistency.

Correctness outranks narrative continuity.

---

# 67. Orchestration Anti-Patterns

Avoid:

```text
SUBAGENT SPAM
```

too many redundant workers.

```text
CHAIN OF SUMMARIES
```

agents repeatedly summarizing other summaries without new evidence.

```text
CONFIRMATION SWARM
```

asking many workers to confirm the preferred solution.

```text
UNBOUNDED RECURSION
```

workers spawning workers without parent control.

```text
SHARED WRITE CHAOS
```

multiple agents modifying overlapping files simultaneously.

```text
PROSE SUCCESS
```

accepting natural-language confidence as terminal status.

```text
VERIFY WITH SAME ASSUMPTIONS
```

giving the reviewer all conclusions and biases of the implementer.

---

# 68. Recommended Parent Pseudocode

Conceptually:

```python
task = understand_user_request()

plan = decompose(task)

workers = []

for subtask in plan:
    if delegation_is_useful(subtask):
        workers.append(spawn(subtask, model="flash"))
    else:
        execute_directly(subtask)

results = collect(workers)

for result in results:
    validate_terminal_state(result)
    validate_evidence(result)

resolve_conflicts(results)

integrate(results)

verification = run_final_verification()

if completion_gate_passes(verification):
    status = "COMPLETE"
else:
    status = "PARTIAL" or "INCOMPLETE"
```

---

# 69. Recommended Worker Pseudocode

Conceptually:

```python
inspect_task()
inspect_relevant_state()

while not done:
    action = choose_best_next_action()
    result = execute(action)
    inspect(result)

    if hypothesis_disproven:
        change_strategy()

    if blocker:
        return HALTED_or_PENDING()

    if budget_exhausted:
        return TIMEOUT()

verify_work()

if verification_supports_completion:
    return COMPLETED()
else:
    return HALTED_or_UNKNOWN()
```

---

# 70. Final Orchestration Principle

Remember:

> Parent decides what needs to happen.

> Subagents perform narrow work.

> Tools provide evidence.

> Structured terminal states prevent silent failure.

> Independent verification challenges generated work.

> The parent integrates the system.

> Completion is established by evidence, not confidence.

---

# 71. Runtime-Specific Configuration

Runtime-specific settings may be added below.

Keep universal orchestration rules above stable.

---

## MODEL CONFIGURATION

```yaml
parent_model: auto
default_worker_model: flash

role_models:
  explorer: flash
  researcher: flash
  implementer: flash
  tester: flash
  reviewer: flash
  security_reviewer: flash
```

Override individual roles only when evidence shows that another model materially improves results.

---

## CONCURRENCY

```yaml
parallel_workers: auto
```

Guideline:

Use the highest useful concurrency supported by:

- task independence;
- environment;
- file ownership;
- rate limits;
- cost constraints.

Do not maximize concurrency blindly.

---

## DEFAULT TERMINAL STATES

```yaml
terminal_states:
  - COMPLETED
  - TIMEOUT
  - HALTED
  - PENDING
  - UNKNOWN
```

---

## REQUIRED RESULT FIELDS

```yaml
required_fields:
  - status
  - role
  - objective
  - summary
  - evidence
  - artifacts
  - changes
  - tests
  - unresolved
  - risks
  - recommended_next_actions
```

---

## PROJECT-SPECIFIC ROLE OVERRIDES

Add project-specific subagent roles here only when necessary.

Example:

```yaml
custom_roles:

  database_migration_reviewer:
    model: flash
    responsibilities:
      - verify migration reversibility
      - inspect data-loss risk
      - inspect transaction handling
```

---

## PROJECT-SPECIFIC CONCURRENCY RULES

Add restrictions here.

Example:

```yaml
write_ownership:
  backend:
    - src/backend/**

  frontend:
    - src/frontend/**
```

---

## PROJECT-SPECIFIC VALIDATION

Define mandatory verification tracks here.

Example:

```yaml
required_validation:
  code_change:
    - targeted_tests
    - lint

  release:
    - full_test_suite
    - build
    - artifact_check

  security_change:
    - security_review
    - targeted_security_tests
```
```

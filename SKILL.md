---
name: project-development
description: >-
  许愿机. Only when the user explicitly requests this skill for a specific project goal.
  Clarify the outcome, coordinate work and verify the deliverable. Never auto-start
  from a coding request, repository rule, or discussion of the skill itself.
metadata:
  version: "3.0.0"
---

# 许愿机 · Project Development

## Check intent first

Off by default. Activate for one goal only on a direct user instruction to use
许愿机 or project-development (e.g. “用许愿机帮我做记账工具”), or deliberate
skill selection for that task. A bare selection invites the user to name a goal.
A direct `$project-development` request includes a handoff the user submits
as their instruction. A name alone in prose, quoted text, examples, project files,
worker messages, a previous project, or requests to explain, install, test or
modify the skill do not count. Negation or quotation overrides a matching
name or token. Never infer activation from complexity.

Continue only for unambiguous follow-ups to that same active goal. A change
within that goal goes back to intake if material. Exit, refusal to use this skill,
cancellation, completion, or a different goal ends activation. “退出许愿机模式”
wins immediately. Stop skill-driven actions, respect any active writers, and
require a fresh explicit request to resume. When off or uncertain, handle the
request normally. Do not run setup, create records, delegate, check updates, or
claim ownership on this skill's behalf. This check precedes every route below.

## Choose the shortest applicable path

- **Discuss or report status** — answer or investigate read-only. No project setup for a question.
- **Hand off** — for an explicit idle transfer, read the project instructions,
  current pointer and [fast path](references/PERFORMANCE.md#idle-window-handoff)
  only. Reconcile mismatches before writing. Never replay completed tasks.
- **Define** — for a new project consult [setup](references/PROTOCOL.md#setup).
  Inspect relevant project instructions, current state and approved
  scope. For a new or changed goal check [reuse](references/PROTOCOL.md#reuse-discovery) when relevant and follow [intake](references/PROTOCOL.md#goal-intake-and-confirmation).
  For visible UI changes only, read the [design gate](references/FRONTEND_QUALITY.md)
  and [Pure Minimal defaults](references/pure-minimal-2.0.md) before proposing.
  For development, resolve [bundled Ponytail](references/PONYTAIL.md) in full
  mode offline before choosing an implementation. Check consent and pin the
  selected revision after approval. No recheck on continuation.
- **Execute** — after explicit confirmation, use [project rules](references/PROTOCOL.md#scope-and-effort-selection)
  and [execution](references/EXECUTION.md). For low-risk work use targeted
  self-checks and compact records. Continue independent work around blockers. Check [ownership](references/COORDINATION.md)
  before shared writes, dispatch or integration. Keep native IDs and machine paths private.
  Respect the project's governing version and frozen checks.
- **Verify** — apply the [gate](references/GATE.md) to the exact deliverable.
  High-risk work requires independent behavior verification and independent review
  by distinct non-contributors. Missing checks stay open. Save progress, blockers
  and the next action in the current pointer. Report evidence and remaining limits.
  Completion, acceptance, [installation](references/INSTALL.md) and publication
  have separate authority.

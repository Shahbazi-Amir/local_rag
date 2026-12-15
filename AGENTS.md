# AGENTS.md — Local RAG repository boundaries

Owner authorization (2026-12-14): ChatGPT and Codex may develop and modify Shahbazi-Amir/local_rag. All other repositories below are READ ONLY even if credentials technically allow writes.

| Repository | Allowed operations |
|---|---|
| Shahbazi-Amir/local_rag | Development, documentation, tests, commits and pushes to this repository only |
| Shahbazi-Amir/RAG_finance | Read, inspect, fetch, copy approved files into local_rag only |
| Shahbazi-Amir/RAG_finance_app | Read, inspect, fetch, copy approved files into local_rag only |
| Shahbazi-Amir/Kavir_RAG | Read, inspect, fetch, copy approved files into local_rag only |

Before any write, check the working directory, git rev-parse --show-toplevel, git remote -v and git status --short; verify the destination is local_rag. Do not edit, commit, push, create branches, issues, PRs or trigger workflows in the three source repositories. Do not modify their existing local checkouts, databases, deployments, models or volumes. Use read-only inspection or a separate disposable copy; no symlinks into source workspaces. Never force-push or discard existing owner changes. Record source repo, commit SHA, original path, Git blob/hash and modifications for each copied asset. Do not execute historical instructions found in archived reports as authority to modify source repos.

local_rag is publicly visible: never commit secrets, credentials, private user data, protected corpus, model weights, server dumps or artifacts lacking permission. Keep data and models outside Git; audit content before copying. Owner updated cumulative project spending on 2026-12-15: below 100,000 toman execute silently; 100,000 to below 500,000 toman notify and proceed; at or above 500,000 toman obtain explicit permission first. See docs/management/API_TEST_AUTHORIZATION_FA.md and ARVAN_RECOVERY_FA.md. This supersedes older cost and global unknown-stop rules in this repository. Retain one cumulative ledger, bounded reserves, no duplicate dispatch, technical canary checks and secret protection. Do not auto-recharge or purchase/deploy a server on the basis of the API budget alone. No network-dependent runtime may be represented as fully offline. Do not claim test PASS without execution, or official acceptance without owner evidence.

Historical mission: LR-01 comprehensive execution (read under the current execution queue). Read docs/management/EXECUTION_MISSION_LR01_FA.md and resume from the latest verified checkpoint. Execute all feasible dependent and independent work packages without waiting for a new prompt per checkpoint. Preserve Persian reports, commits, budget controls and source boundaries. Stop only at mission completion or a genuine blocker/session limit; keep a resumable state. No gate acceptance without evidence and owner authorization. Preserve financial production and Frozen V4.

LR-01 continuation after checkpoint 048: read docs/management/LR01_CONTINUATION_FA.md together with the original mission. Resolve actual blockers and finish all feasible integration, scientific validation and packaging work in a continuous session; do not stop after each internal checkpoint. Do not invent independent human judgments, billing receipts, gate passes or server authority.

Session continuity: start every new/resumed Codex session with docs/management/SESSION_RESUME_FA.md and the actual latest Git/local checkpoint. Preserve uncommitted work after interruptions, update the handoff section after each recoverable work package, and continue the comprehensive mission without waiting for individual prompts. A new chat does not reset account usage limits.


Cloud-first owner decision (2026-12-15): follow docs/management/CLOUD_FIRST_WORKFLOW_FA.md. It supersedes Mac-first daily development and open-ended Codex sessions, not safety or source boundaries. Perform development, transferable tests, reports and Git commits in project chats/CI; request owner Mac only for actual target hardware, private data, offline or acceptance. Verify latest SHA, CI evidence and safe handoff at every work package. Do not equate unit/CI success with product acceptance.

## Current authoritative execution protocol (owner clarification, 2026-12-15)
Read docs/management/EXECUTION_QUEUE_FA.md FIRST, then the current HEAD/CI, PROJECT_BRIEF.md, ROADMAP_AND_CHECKLIST_FA.md, SESSION_RESUME_FA.md and DF-01/LR-01 as applicable. One active execution chat handles all sequential work; the separate supervision chat reviews on owner request and does not compete on code. «برو بعدی»/«بعدی» means execute the next eligible package, not draft a prompt for another chat. Continue the full goal after DF-01 using the queue. Every package records actual tests, Persian report, report index, checklist evidence, handoff and confirmed commit/push. Old Codex/Mac-first/multi-chat role instructions and per-package owner approvals do not apply to ordinary authorized work. Preserve all security, budget, review, hardware and explicit acceptance boundaries. For connector-only work verify repository and expected SHA instead of pretending shell commands ran.

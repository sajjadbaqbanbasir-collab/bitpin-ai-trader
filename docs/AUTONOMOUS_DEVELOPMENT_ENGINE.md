# Autonomous Development Engine — implementation status

## Phase 1: development-cycle supervisor

The Autonomous development supervisor workflow has been added to GitHub Actions.

- Triggers: manual, changes to its own workflow/docs, and every 12 hours (`17 */12 * * *`, at 00:17 and 12:17 UTC).
- Permissions: read-only (contents: read, pull-requests: read).
- Fail-closed guardrails: PR #1 must remain open and Draft, target main, use the permitted feature branch, and match the current branch HEAD.
- Validation: compileall and the complete standard-library test suite.
- Output: a JSON cycle report uploaded as an artifact for 14 days.
- Concurrency: overlapping runs are serialized and are not cancelled.

## Explicit capability boundary

This phase is NOT a code-generation or code-editing agent. It verifies project state and validates existing code only. No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure. Therefore this workflow intentionally has no contents-write permission and cannot create commits, update branches, merge pull requests, or access trading operations.

## Phase 2 entry criteria: coding agent

Before enabling an agent that changes code, a free and reliable runtime must be identified and tested. The future agent must:
1. Work only on the approved feature branch.
2. Produce small, reviewable changes.
3. Run tests before committing.
4. Stop on failure or ambiguity and never touch main.
5. Have no access to exchange credentials, live-order paths, or financial operations.

Until these conditions are met, this system is a supervisor and validator only. It must not be described as autonomous code development.

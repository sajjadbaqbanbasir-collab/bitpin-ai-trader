# OpenHands integration — setup and operating contract

## Current integration state

The repository now includes an `AGENTS.md` policy file. OpenHands Agent Canvas automatically loads repository guidance from `AGENTS.md` into agent context. This gives an OpenHands coding agent the project-specific branch, cost, testing, and financial-safety rules.

**This repository change does not install or start an OpenHands runtime, authorize GitHub access, or create a running Cloud automation.** Those actions require an OpenHands account session and an explicit GitHub repository authorization by the owner.

## Zero-cost route to try first

Use [OpenHands Cloud](https://app.all-hands.dev), described by OpenHands as its free hosted version. Its hosted sandbox can keep scheduled automations running while the user's device is off, but conversation/usage limits apply. A free plan or free-routed model must not be treated as unlimited or guaranteed to remain free.

1. Open [OpenHands Cloud](https://app.all-hands.dev) and sign in.
2. Connect GitHub and authorize only this repository if the consent screen permits repository-level selection. Do not grant organization-wide access when repository-only access is available.
3. Add `sajjadbaqbanbasir-collab/bitpin-ai-trader` as the workspace.
4. Select the permitted branch `feature/memecoin-intelligence-paper-first`; do not select `main` as a working branch.
5. Confirm that the agent can read `AGENTS.md` and follows its constraints before allowing any write operation.
6. Choose only a model explicitly shown as free in the current account UI. Set a conservative conversation/iteration limit. If a payment method, paid key, or charge is required, stop; do not proceed.
7. Create a scheduled repository-maintenance automation only after the first supervised test task succeeds. Use the schedule in UTC and keep the existing GitHub Actions supervisor as an independent read-only validator.

## First supervised task prompt

Use this prompt for the first OpenHands conversation:

> Inspect this repository and its current Draft PR #1. Read AGENTS.md first and obey it. Work only on feature/memecoin-intelligence-paper-first. Do not merge or alter PR #1. Do not access exchange credentials, account endpoints, live trading, or paid services. Start with a read-only audit: map unfinished product capabilities to existing implementation and tests, identify the single highest-value safe capability that can be completed using public data and paper/research-only execution, and propose a small implementation plan with acceptance criteria. Do not edit files until the audit confirms all branch and PR invariants and confirms that the task needs no secrets or paid service.

For later implementation tasks, require small commits, focused tests, a complete test run, and a final diff review. The agent must stop on any ambiguity or failed safety invariant.

## Recommended automation behavior

- Trigger: scheduled run or explicitly selected repository event.
- First action: verify PR #1 is open + Draft + base `main` + head branch is the permitted feature branch; verify branch HEAD equals PR head SHA.
- Work: one bounded product capability per run, chosen from the product traceability matrix; no broad refactors.
- Validation: run relevant tests and the repository's full test suite; stop on failure.
- Output: commit on the permitted feature branch only, with an audit summary and CI links.
- Never merge, enable live trading, use exchange credentials, or spend money.

## Important limits

- OpenHands Cloud is hosted and supports Git integrations and event automations, but it limits conversations. Check the current account's displayed limits before scheduling repeated runs.
- Agent Canvas installed locally is open source, but a local process stops when its terminal/process stops. It is not an always-on server unless run on an always-on host.
- A free software license does not make compute or model inference free.
- The existing `Autonomous development supervisor` GitHub Actions workflow remains read-only. It validates guardrails and tests; it is not the coding agent and must not be described as one.

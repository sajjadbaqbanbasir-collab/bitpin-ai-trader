# AGENTS.md — mandatory repository instructions for coding agents

These instructions apply to every AI coding agent, including OpenHands.

## Repository and branch boundaries
- Repository: sajjadbaqbanbasir-collab/bitpin-ai-trader.
- The only permitted working branch is `feature/memecoin-intelligence-paper-first`.
- Never commit to, push to, create a PR from, or otherwise modify `main`.
- Pull request #1 must remain open and Draft, with base `main` and head `feature/memecoin-intelligence-paper-first`. Never merge it, close it, mark it ready, retarget it, or replace it.
- Before editing, verify the checked-out branch, PR #1 state, base/head refs, and that branch HEAD matches PR HEAD. Stop if any check fails.
- Keep changes small and reviewable. Do not rewrite history or force-push. Do not overwrite concurrent changes; re-fetch and reconcile.
- Never alter branch protection, repository settings, Actions permissions, secrets, or workflows to grant an agent broader authority.

## Financial and exchange safety — absolute
- No real orders, trading, deposits, withdrawals, transfers, account changes, or live broker calls.
- Do not request, read, print, copy, store, or expose Bitpin credentials, API keys, Telegram tokens, model keys, or other secrets.
- Use only public, read-only market/news data. Do not authenticate to Bitpin.
- Research, screening, replay, and paper simulation are allowed only when their outputs explicitly remain paper/research-only.
- `guard_paper_runner` applies only to the paper CLI Runner. Never claim that it disables every live CLI or LiveBroker entrypoint.
- DEX/on-chain data may be researched read-only; it must never become an execution route for Bitpin.
- Do not weaken fail-closed checks, risk gates, freshness checks, contract verification, or paper/live separation to make tests pass.
- A passing test, model opinion, or candidate screen is not permission to trade.

## Cost and external services
- Zero-cost operation is a hard requirement. Do not add paid APIs, paid model providers, subscriptions, or services that incur usage charges.
- Do not assume a free tier is unlimited or permanent. If the only available route requires payment or a secret, stop and report the blocker.
- Do not add a model/API credential to GitHub Actions, repository files, or logs.

## Engineering workflow
1. Inspect the relevant code, tests, and existing product traceability requirements before proposing changes.
2. Implement the smallest complete product capability; do not substitute documentation-only work for a requested code feature.
3. Add or update focused tests for behavior and safety invariants.
4. Run relevant tests and the full standard-library test suite when feasible; report exact commands and results.
5. Inspect the diff for secrets, unsafe execution paths, accidental scope expansion, and unrelated changes.
6. Commit only to the permitted feature branch. Leave the PR open and Draft.
7. Report commit SHA, changed files, test counts (unique tests vs total executions where applicable), failures/skips, and live Actions URL. Never invent results.

## Required stopping conditions
Stop without modifying code if branch/PR invariants fail, credentials are needed, an operation could reach live trading, cost cannot be proven zero, external data is incomplete in a way that affects safety, or tests reveal an unresolved safety regression. Explain the exact blocker and the safest next action.

## Scope
Prioritize completing product capabilities and their necessary safety tests. Do not spend cycles inflating test counts, performing unrelated hardening, or claiming project completion from commit volume.

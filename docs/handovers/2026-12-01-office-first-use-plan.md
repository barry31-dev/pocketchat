# First-use planning handover

2026-12-01 · Documentation only · Base:
`8017ccb801d420f110be10d4291819198703f21e`.

Goal: include first-use guidance and configuration in the existing roadmap as
the first complete user outcome after development resumes. Treat “login” as local
first use; retain a separate decision for accounts and cloud identity.

Not doing: implementation, product tests/build, real provider calls, research
refresh/target execution, queue/release-ledger changes or runtime/schedule
activation. M2 remains paused; research and sync configuration is untouched.

Exclusive write scope: `CHANGELOG.md`, `docs/chat-office-roadmap.zh-CN.md`,
`docs/office-first-use.md`, this handover and
`docs/review-office-first-use-plan-v1.json`.

Done when: reachable no-config startup, fixed workspace/config authority,
non-secret settings, saved/effective/tested separation, explicit network calls,
first useful result, skip/restart/returning-user behavior, lifecycle and O01–O12
are specified; both research lines and gaps are explicit; docs checks and an
independent review cover the actual diff.

Budget / stop: one documentation pass and necessary review corrections. Do not
start O1 implementation, its future engineering windows or the P2 parser decision.
Rollback: reviewed history-preserving documentation revert; no runtime migration.

The [roadmap](../chat-office-roadmap.zh-CN.md#45-首次使用引导与配置o1-先行) owns
ordering. The [feature plan](../office-first-use.md) owns first-use behavior and
O01–O12. Reuse the versioned reference synthesis, not a new claim to have read
research originals or executed competitors. The actual missing entry was
identified by static reading: run_web refuses missing config/credentials before
starting a server. Existing doctor is offline and model choice only switches
owner-loaded profiles. Source type C and runtime verification remain separate.

See [the planning review](../review-office-first-use-plan-v1.json) for actual
documentation checks and independent review. Product/provider/browser acceptance,
shell-instruction execution and future schedules are **not run**. O01–O12 are
planned checks, not pass claims. Normal reviewed documentation integration is
within standing authorization; formal release remains separate.

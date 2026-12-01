# CLI first-use planning handover

2026-12-01 · Documentation only · Base:
`918d6ad448206d532e9fb984bd79d85001ad8f96`.

Goal: narrow O1 to terminal configuration and the first usable conversation,
without manual JSON edits or an office-workspace prerequisite. Returning users
must be able to resume, inspect, edit or switch configuration.

Not doing: implementation, product tests/build, real provider calls, competitor
execution, research-original refresh, schedule/runtime activation, queue/lease
or release-ledger changes. M2 remains paused. No prohibited source is accessed.

Exclusive write scope: `CHANGELOG.md`, `docs/chat-office-roadmap.zh-CN.md`,
`docs/office-first-use.md`, `docs/cli-first-use.md`, this handover and
`docs/review-cli-first-use-plan-v1.json`.

Done when: the CLI design fixes startup/config authority, minimal fields,
environment-only credential references, shared setup/settings, basic profile
management, temporary/default separation, first-chat/restart/error behavior,
data lifecycle and C01–C12; web O01–O12 and existing A/OF identifiers retain their
meaning; scoped documentation checks and independent review are recorded.

Budget / stop: one planning pass and necessary review corrections. Do not begin
the future implementation checkpoints, restore development or modify automations.
Rollback: a reviewed documentation revert; no runtime or data migration.

The [roadmap](../chat-office-roadmap.zh-CN.md#45-首次使用引导与配置o1-先行) owns
ordering; [CLI first-use](../cli-first-use.md) owns O1 behavior/C01–C12.
[The previous web plan](../office-first-use.md) is explicitly deferred and
retains its O01–O12 rather than relabeling them as CLI results. Historical
planning handovers/reviews are not rewritten.

Static reading found that `/model` selects a configured profile temporarily,
`upsert_profile` replaces a whole record, and the agent's config lookup includes
a fallback that normal profile commands do not share. The new manager must pin
the agent's actual target and merge edits into validated raw records. Existing
JSON/CLI behavior remains compatible. These are C findings, not runtime passes.

Both R lines are reused from the versioned synthesis with their original scope
and gaps. Official CLI pages were read for narrow D observations; Gemini
`/settings` was not independently established, and no competitor was executed.
Read-source evidence and implementation acceptance remain separate.

The [planning review](../review-cli-first-use-plan-v1.json) records actual
documentation checks and review. Product/CLI/provider/user/cross-platform
acceptance, shell-instruction execution and future schedules are **not run**.
After an explicit development-resume instruction, reserve the exact files and
write a red-first implementation plan for the first checkpoint. No deployment,
push, PR, main integration or formal release is implied by this local plan.

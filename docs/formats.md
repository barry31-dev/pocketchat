# File formats

This document describes every file `pocketchat` writes, the version key each
one carries, and the compatibility rules between versions. It matches the
code of this release; each section names the module that owns the format.

The rule that governs all of them: **nothing already written is ever
rewritten.** Session files, traces, request snapshots and comparison
manifests are created exclusively and only ever appended to; a migration
reads an old file and writes a new one, leaving the original in place.

## Session files — `sessions/<name>.jsonl`

Owner: `pocketchat.sessions`. Schema version: **1** (header key
`schema_version`, written since the v0.3 identity layer; files written
before it have no such key and are the legacy format).

A session file is JSONL: one header line, then one line per message.

Header (schema version 1):

| key | meaning |
|---|---|
| `session` | the run id that owns the conversation |
| `trace` | the trace path, relative to this file |
| `created` | when the session started |
| `pocketchat_version` | the version of the program that wrote it |
| `schema_version` | the file format's version (`"1"`) |
| `conversation_id` | the dialogue this file belongs to |
| `branch_id` | the path through that dialogue |
| `parent_branch_id` | present only on files that were branched |
| `parent_turn_id` | the parent turn this file continues from |

Message line: `role` (`user` or `assistant`), `content`, and `turn_id`
(`turn_NNNNNN`, derived from the line's position). A completed assistant line
may carry additive `tool_context`: the ordered provider messages from that
turn's tool loop, including assistant `tool_calls` and matching `role: tool`
results, before the final assistant `content`. New readers validate and expand
it when rebuilding model context; readers that consume only `role` and
`content` continue to see the same user/final-assistant exchange.

Compatibility:

- A file with no `schema_version` key is a legacy v0.1/v0.2 file. It reads
  unchanged; its conversation and branch ids read as `not recorded`, its
  turn ids come from the lines' positions, and it is never rewritten to
  gain keys it did not have.
- A file with an unknown `schema_version` was written by a newer pocketchat
  and is refused (`no such session` never covers this; the error names the
  version).
- A legacy file cannot be upgraded in place (append-only). To continue an
  old conversation under the identity model, copy it into a new session and
  keep the original; `branch` refuses files without a conversation id for
  the same reason.
- `tool_context` is optional and additive within schema 1. Files without it are
  never rewritten to gain it. A malformed or unpaired tool context is refused
  rather than partially sent to a provider.

## Traces — `traces/<run-id>.jsonl`

Owner: `pocketchat.trace`. Schema: Agent Trace Doctor `trace.schema.json`
v1 (shipped in `pocketchat/schemas/`). Event-only export (`export --format
trace`) copies the bytes unchanged; schema and cross-event validation stay
with `trace-doctor validate`.

For streamed responses, `time_to_first_token_ms` remains the first non-empty
reasoning or content delta. Additive `first_delta_kind`,
`time_to_first_reasoning_ms` and `time_to_first_content_ms` distinguish those
two delta kinds. They describe PocketChat's recorder, not a provider's
official TTFT definition, and are absent when the corresponding delta did not
arrive.

`retry.attempt` and `fallback.activated` are additive trace events. The first
records a planned physical request retry and its backoff; the second records
one-hop fallback activation after the primary budget is exhausted. Neither
event means recovery succeeded: the terminal `run.*` event remains the only
outcome.

## Request snapshots — `traces/requests/<run-id>.turn-N.json`

Owner: `pocketchat.request`. Schema version: **1**.

| key | meaning |
|---|---|
| `schema_version` | `"1"` |
| `run_id` | the run that sent the request |
| `profile` | the profile it went out under (may be empty) |
| `created` | when the request was sent |
| `request` | the body exactly as sent, no headers |
| `request_sha256` | SHA-256 of the canonical body bytes |

The digest is over the body alone (`canonical_bytes`: sorted keys, fixed
separators, trailing newline). A snapshot whose body contains the configured
credential is never written — the writer fails closed. Snapshots are created
exclusively and never rewritten; `replay --dry-run` recomputes the digest
and reports a mismatch rather than trusting the stored value.

## Context projection sidecars — `traces/requests/<run-id>.turn-N.projection.json`

Owner: `pocketchat.session` + `pocketchat.context_projection`. Schema version:
**`pocketchat-context-projection.v1`**. A sidecar exists only when layered
projection is enabled. It carries metadata, not a second copy of the request
body: the request snapshot remains the exact body sent.

The sidecar binds the request snapshot digest, selected message count, source
and projection SHA-256 values, evidence references, omission reasons and the
64 KiB sidecar limit. Opt-in memory recall adds a `memory_recall` summary with
the query digest and selected/excluded counts; the request snapshot remains the
authority for the exact excerpts sent. It is created exclusively beside request snapshots and
is never rewritten. If request snapshot or sidecar creation fails on the
projection path, no request is sent. A sidecar is evidence for the selection
that produced a request; it is not task acceptance or publication proof.
`replay --dry-run` validates an adjacent sidecar when present and never searches
the current memory store. Checkpoint `context_bindings` may bind the request,
sidecar and recall-set digests so missing artifacts refuse at resume time.

## Comparison manifests — `comparisons/<comparison-id>.json`

Owner: `pocketchat.compare`. Schema version: **1**.

Keys: `schema_version`, `comparison_id`, `created`, `prompt`,
`base_context` (`session` reference, `messages` count, `context_chars`),
`runs` — one entry per profile with `profile`, `run_id`, `trace`,
`request`, `status`, `duration_ms`, `usage`, `cost_usd`, `output_summary`,
`error`. The manifest is an index: it names where the evidence lives and
copies none of it. Created exclusively, never rewritten, so the measurement
it records cannot be revised.

## Recovery records — `.pocketchat/recovery/`

Owner: `pocketchat.recovery`. Checkpoint manifests use schema version
`pocketchat-checkpoint.v1`; rewind transactions use
`pocketchat-rewind.v1`. A checkpoint records the source session/trace, the
completed `turn_id`, message count and SHA-256 digest of that exact message
prefix, including additive `tool_context` when present. A rewind transaction records its checkpoint, generated target,
branch identity and `prepared`/`completed` state.

Checkpoint manifests are created once and never rewritten. A rewind
transaction is intentionally updated from `prepared` to `completed` after the
generated target verifies; this is the crash-recovery boundary. Neither file
rewrites the source session or trace. Unknown schema versions are refused.

A Task Run checkpoint adds `task_id`, `step_id` and `policy_sha256` to the same
manifest. The three fields are all present or all absent: legacy checkpoints
keep their old checkpoint/rewind semantics, while `task resume` refuses legacy
or partial bindings. A task checkpoint is only written after the latest task
step ended `completed` or `refused`, and the checkpoint step itself counts
against `max_steps`. Resume validates policy digest, task record state/order,
checkpoint identity and tool context before the first new byte; a prepared
rewind transaction is recovered rather than duplicated.

## Task policy — operator-supplied JSON

Owner: `pocketchat.task_policy`. Schema version: **`pocketchat-task-policy.v1`**
(`schemas/task.schema.json`, `$defs.policy`).

A task policy is the document that authorizes a bounded task run, so it is read
strictly: an unknown field at any level is refused rather than ignored. A policy
that silently accepted a field nobody declared would read as a narrower grant
than it actually was.

| key | meaning |
|---|---|
| `schema_version` | `pocketchat-task-policy.v1` |
| `objective` | the one sentence the task tries to make true |
| `workspace_root` | directory inside the workspace the task works in; `.` is the workspace |
| `max_steps` | hard ceiling on recorded steps (1-64); reaching it stops the task |
| `max_tool_calls` | tool calls across the task (1-64), including ones that fail |
| `max_context_chars` | character budget handed to the existing compaction |
| `max_turn_tokens` | per-turn token budget enforced by the existing guardrail |
| `max_session_tokens` | optional whole-task budget; must be at least `max_turn_tokens` |
| `tools` | grants for `read_file`, `write_file` (create-only) and `memory_search` |
| `delegate` | optional finite serial delegation, `enabled` false by default |

Allowlisted paths are workspace-relative. An absolute path, an empty segment, a
`.` segment and any `..` are refused rather than normalized away: the grant is
compared against what the tool layer resolves, and a path that only becomes safe
after rewriting is a path nobody read. `write_file` cannot be widened to
overwrite. Only these three tools exist; a tool the policy names but the package
does not implement is a refusal, not a no-op.

## Memory v2 records — `.pocketchat/memory.v2.jsonl` (candidate-only)

Owner: `pocketchat.memory_migration`. Schema version:
**`pocketchat-memory.v2`**. The default `memory` commands still read and write
`.pocketchat/memory.jsonl`; v2 is available only through the explicit
`memory propose/migrate/accept/retire/forget --store` operations documented in
[cli.md](cli.md). `memory propose` writes an unverified candidate; acceptance
remains a separate operator action.

Each non-empty JSONL line is one closed record. Unknown or missing fields are
refused. The content digest is the lowercase SHA-256 of the UTF-8 content.
`created`, `updated` and the optional lifecycle timestamps are RFC 3339 UTC
values with an explicit `Z`; `updated`, `expires_at` and `retired_at` cannot
precede `created`. Every source reference is a closed
`{kind, ref, sha256, scope}` object, and references must be unique within a
record. A `verified` record needs at least one digest-bound source reference.

Admission and fact verification are separate. `accepted` requires a non-empty
`accepted_by`; a `candidate` cannot claim one. A retired or conflicted record
may retain the approver that admitted it earlier. `sensitive` is optional and
defaults to false. Retirement requires `superseded_by` or `retired_at`, and
conflict requires `conflict_with` with at least one non-empty memory id. A
record cannot supersede or conflict with itself. An `accepted` record must
still be `verified` or explicitly
`not_required`; stale `pending`, `unverified` or `not_run` records are refused.

The pure migration accepts only the exact v1 field set, reads the bounded v1
store, and exclusively creates a new file inside the workspace. It refuses an
existing target, a target whose resolution escapes the workspace, and an
unknown or malformed v1 record. Target-parent traversal is descriptor-relative
and no-follow; the final file is created with `O_EXCL|O_NOFOLLOW`. Platforms
without no-follow source-open or directory-descriptor support are refused
rather than falling back to path-based reads or writes. The v1 source remains
byte-for-byte unchanged.
Migrated records are always `source_kind: legacy_explicit`,
`verification_status: unverified` and `admission_status: candidate`; no source
fact absent from v1 is invented.

## Task records — `.pocketchat/tasks/<task-id>.json`

Owner: `pocketchat.tasking`. Schema version: **`pocketchat-task.v1`**
(`schemas/task.schema.json`, `$defs.task_record`).

One record per task, holding what no other artifact owns: how many steps the
task took, which state it is in, and why it stopped. It is created exclusively
and appended to through an atomic replace, so a crash leaves either the old
record or the new one and never half of either. Readers validate the closed
record and step shapes before reporting: the file's `task_id` must match its
name, step indexes must be contiguous and within the declared budgets, and a
terminal state must carry a non-empty `terminal_reason` while an active state
must not carry one.

| key | meaning |
|---|---|
| `schema_version` | `pocketchat-task.v1` |
| `task_id` | `task_<hex>`; also the record's filename stem |
| `created` | RFC 3339 UTC |
| `objective` | copied from the policy |
| `policy_sha256` | digest of the canonical policy document |
| `state` | one of the states below |
| `max_steps` / `max_tool_calls` | the bounds the policy declared |
| `workspace_root` | the root the task worked in |
| `terminal_reason` | present only when the record says one; never inferred |
| `steps` | appended list of `index`, `kind`, `state`, optional `tool`, `detail`, `run_id`, `checkpoint_id`, `recorded` |

States and the closed transition table:

```text
created      --start-->      running
running      --checkpoint--> checkpointed --resume--> running
running      --interrupt-->  interrupted  --resume--> running
running      --complete-->   completed
running      --fail------>   failed
running|checkpointed|interrupted --cancel--> cancelled
```

`created`, `running`, `checkpointed` and `interrupted` are active; `completed`,
`failed` and `cancelled` are terminal and cannot restart. An event the table
does not name is refused rather than ignored, and a terminal transition requires
a recorded reason.

The record is an index, not a copy: a step names the `run_id` whose trace holds
the model and tool evidence, and names the `checkpoint_id` whose manifest holds
the recovery boundary. It duplicates no trace fact, so it cannot disagree with
one. `policy_sha256` is what makes a resume honest — a resume under a policy
that digests differently is a different task and is refused.
The checkpoint's `task_id` is likewise checked against the task named by the
resume command before any recovery target is written.

## Selection records — `comparisons/<comparison-id>.selection.json`

Owner: `pocketchat.selection`. Schema version: **1**.

Keys: `schema_version`, `comparison_id`, `run_id`, `profile`,
`selected_at`, and optional `note`. One decision per comparison,
exclusive-create: the manifest is never rewritten and a second `select` is
refused. `--into` writes its exchange into a session file (see above); the
selection record is what ties that session back to the comparison.

## Index — `index.sqlite`

Owner: `pocketchat.indexing`. Schema version: **1** (in the `meta` table).

A derived index over the evidence files: one row per conversation branch,
comparison, comparison run and reported problem, plus the sha256 of every
source file. It holds no fact of its own and no command reads it — delete
it and every answer is unchanged. Rebuilding is always whole (no
incremental update), and an index whose recorded digests disagree with the
workspace reports `stale` and exits non-zero. Two builds over the same
bytes are byte-identical on the SQLite this release was verified with (the
index carries no clock); across SQLite versions only logical equivalence —
the same rows — is promised.

## CLI output records

`workspace`, `history`, `search`, `diff` and `index --json` print JSON
records whose `schema_version` is `1` where they carry one (the workspace
graph and the query records do; the index report does not). Paths inside
them are relative to the workspace and no record carries a clock except
where a file itself records one.

## Compatibility policy

The stable v1.0 compatibility promise, including runtime matrix and deprecation,
is in [compatibility.md](compatibility.md). A format version listed here is
stable within v1.0.x; adding fields is additive, while changing an existing
field's meaning requires a new major version.

## Migration rules

- Old files read unchanged and are never backfilled.
- Migration to a new format means writing a new file beside the old one,
  which stays untouched.
- A reader that meets a version it does not understand refuses with the
  version named, rather than guessing at fields it has never seen.

## Unreleased: acceptance plan and historical receipt

`pocketchat-acceptance-plan.v1` is a separate closed operator input, not an
extension of `pocketchat-task-policy.v1`. `pocketchat-acceptance.v1` receipts are
exclusively appended in `.pocketchat/acceptance/<task-id>/<acceptance-id>.json`.
They bind canonical task-record/policy/plan identity, recorded time, execution
state and per-check file bytes/SHA-256. Task/step/checkpoint/trace v1 formats
remain unchanged. `schemas/acceptance.schema.json` declares the shapes; runtime
also checks unique ids, hashes, state/reason compatibility and aggregate state.
The receipt embeds the operator plan but public JSON omits it and artifact
bodies. Full field semantics, bounds, historical reporting and unsupported
platform behavior are in [task-acceptance.md](task-acceptance.md).

### Opt-in file-work proposal references

Only a host-activated file-work Session offers `propose_file_change`. Its paired
`pocketchat-tool-result.v1` envelope uses `kind=propose_file_change`,
`status=pending`, and `effect_disposition=pending`: the model has proposed text,
not applied it. `content` is a bounded JSON reference containing `change_id`,
`proposal_sha256`, `path` and `operation`; the complete diff and before bytes
remain in the file-work service/store. A truncated reference is not approval.
The existing read/write/task envelopes and trace schema are unchanged. The
proposal's trace `tool.call.completed` payload records
`file_change_status=proposed` and `change_id`, with the generic effect field
absent because the stable trace enum has no pending classification. A later
trusted file action must have its own evidence; model completion is not that
action. See [file work](file-work.md#session-readpropose-checkpoint).

## Office data backup v1

`pocketchat-office-backup.v1` is a bounded logical snapshot, **not a copy of the
whole workspace directory**. `data.database_version` is 2 or 3; `data.tables` contains
ordered `conversations`, `sources`, `runs`, `messages` and `artifacts` rows.
`sha256` hashes UTF-8 canonical JSON of `data` (sorted keys, compact separators,
non-ASCII preserved). It detects accidental changes, not authenticity/encryption.

The live owner uses SQLite's online backup into a temporary in-memory database
under its mutation lock. Running/stopping requests refuse backup. The database
size and encoded JSON are capped at 32 MiB. Restoring validates version, closed
fields, IDs, source hashes, ownership references, complete message/report pairs,
acyclic predecessor chains and existing per-conversation quotas before creating
a new mode-0700 destination. Imported strings are bound SQL values, never schema
or commands. Publication holds the target's exclusive writer lock. Existing
workspaces/files, symbolic links, malformed/unknown formats and hash mismatches
are refused; the original workspace is not opened by restore or changed.

The snapshot preserves request IDs/receipts, source citation ordering, report
versions and references. Confirmed CLI receipts additionally retain a
`confirmation` digest and `model_snapshot` (`model`, `provider`) in the existing
run payload. These payload additions are supported in all supported database versions.
Schema 3 adds an integer `archived` field (only 0 or 1) to each conversation;
message IDs and the remaining table shapes are unchanged.

Schema 3 introduced archiving; new workspaces now use schema 5 (below). Existing schema 2/3 workspaces retain their version
until `office upgrade` or the browser **Back up & upgrade** action. The owner
first writes a validated, mode-0600 `office-vVERSION-before-upgrade-SHA256.json` in the
private workspace, reads its exact bytes back and syncs the parent directory, then adds the archived column when upgrading version 2 and changes
the version in one transaction. Failure preserves the old schema or rolls the
transaction back; it never deletes the backup. A matching backup from an interrupted
upgrade may be reused; different bytes or unsafe paths are refused. Backups restore into a new directory at their recorded schema version;
version-2 conversations remain unarchived until an explicit upgrade. Implementations refuse unknown newer schema versions rather than downgrading.

Excluded: raw traces/request snapshot files, config/credential stores, service
and browser tokens, browser-local unsent/pending UI state and external exports.
A restored receipt is not a reconstructed raw trace. User material may itself
contain secrets: the backup is **not secret-free** or encrypted. A restore never
re-executes a request, imports a model configuration or claims secure deletion.
Keep the original directory if raw evidence is needed. Future storage upgrades
must first create and verify their own version-appropriate backup.

Message search `message_id` and conversation message `id` are opaque decimal
strings, not JSON numbers; they identify the exact saved message without
JavaScript integer rounding. Backup row IDs retain their integer format.

Message allocation is explicitly ordered. A workspace whose integer message IDs
cannot fit another user/assistant pair refuses new requests before sending; old
receipts, reads and backups remain available. This is not proof of physical
power-loss recovery on every filesystem.


### Office CLI UI state v1

`office-cli-state.json` is a mode-0600, bounded (3 MiB) private UI document,
not the office database or a data-backup member. `schema` is
`pocketchat-office-cli-state.v1`; `workspace` binds the canonical directory/device/
inode; `state` contains `revision`, `current`, `drafts`, `pending`. Draft keys
are conversation IDs or `new`, with `prompt`, `intent`, `source_ids`,
`revision_id`; they do not imply consent or sent history. Pending additionally
pins the exact confirmed request, confirmation hash and optional run ID.

The HTTP state route is native-authentication-only; browser cookies/CSRF do
not grant access to CLI drafts. Only the exclusive workspace owner writes, using exact revision CAS, a private
no-follow temporary file, fsync and atomic replacement. A stale revision, unknown
version, foreign workspace, unsafe linked file, malformed/oversized record or
cross-conversation reference refuses. Copying this file to a different restore
directory is not draft migration. Restore continues to exclude CLI/browser UI
state; it restores data/receipts, not an automatic resend. Directory fsync failure
is an unknown UI-save outcome, not proof of physical power-loss recovery.

Every new office run can carry `model_snapshot` without `confirmation`; the
closed snapshot is `{model, provider}` and requires the original `wire`.
Confirmed runs still require both snapshot and exact hex confirmation. Historical
runs without these additive fields remain readable and restorable.

Stale confirmed-request previews can return the boolean `request_not_accepted`
only when the exact request has no receipt and fails before admission. It is not
a generic 4xx or transport-error interpretation and never authorizes replay.


### Office branch context (database schema 4)

New workspaces use schema 5; schema 4 remains the original branch format. Schema-2/3 workspaces remain readable/writable for
existing operations, but branch creation requires explicit backup-first upgrade.
Data-only backups retain `pocketchat-office-backup.v1` and accept database versions
2, 3 and 4; restore preserves the source database version, not an implicit upgrade.
Old writers refuse schema 4 before interpreting branched history.

A schema-4 run payload records `history_run_ids`: the ordered completed runs used
as its immutable context prefix. Optional `branch_from` names a prior completed
ordinary-chat run in the same conversation and is also part of the exact `wire`.
For a branch the prefix equals the target run's original prefix; otherwise it is
the active path at admission. Legacy runs without a snapshot use the preceding
active path. Failed/cancelled/unknown attempts never change the path. All original
messages, runs and artifacts remain stored; current history is the prefix plus
the most recent successful run, not all rows concatenated. Backup validation rejects
foreign, future, noncompleted, mismatched or cyclic branch ancestry.

Conversation JSON adds `active_run_ids` and `chat_run_ids`; existing `messages`
remains the full chronological archive. Office request/draft shapes accept an
optional `branch_from` only for chat. Branch selection is content, not authority:
consent, model/context-bound preview and original-request recovery rules still apply.
No existing legacy CLI session JSONL format changes.


### Office project foundation data (database schema 5)

A genuinely new workspace creates one logical `project_id` (`project-` plus 32
lowercase hexadecimal characters), empty project instructions at revision 1,
and recall disabled at memory revision 1. Native path-derived service identity
is separate and unchanged. Existing schema 2/3/4 directories keep their version
until explicit `office upgrade`: validated v1 backup bytes are durably written,
read back and directory-synced before one SQL transaction creates metadata.

`pocketchat-office-backup.v2` retains the five original logical tables plus
`project`, `summaries` and `memory`. Project preferences have closed typed fields;
summary references bind message/run IDs, Unicode-code-point ranges and original
UTF-8 SHA-256 digests on the active conversation branch. Memory preserves bounded
original `pocketchat-memory.v2` records at fixed `office-memory.v2.jsonl`.
Normalized replacement DAG checks distinguish candidate provenance from committed
accepted/retired successor edges; missing forgotten historical IDs remain allowed.
V1 backups still accept only database versions 2/3/4 and restore that original
version without synthesizing project identity. V2 restores preserve logical
identity, not transport credentials, current requests or preview authority.

Office memory acceptance is explicit non-factual guidance, not verified facts.
Only original office proposal events with project/text digest binding enter office
acceptance and recall. Replacement acceptance and predecessor retirement publish
in one locked v2 write. Store digest and record revisions guard mutations. Forget
removes an active record but does not erase historical traces, exports or backups.
Project controls and memory actions exist at shared service/CLI boundaries;
frozen request context is now wired; browser controls remain pending this checkpoint.

### Office exact-block revision (database schema 6)

Fresh workspaces remain v5. Explicit `office upgrade --report-revisions` or
`POST /api/report-upgrade {}` admits v5 only after snapshot validation, exclusive
durable backup write, byte-exact readback and parent-directory fsync, then changes
user_version to 6 in one transaction. No table or column changes. Ordinary upgrade
retains 2/3/4 → 5 and is a no-op at 5 or 6. Unsupported secure-I/O hosts refuse
the explicit upgrade. Never downgrade a v6 database in place.

Optional `report_target` in original wire and durable report payload is closed:
`schema_version: pocketchat-report-target.v1`, `version_id`, `block_id`,
`content_sha256`, `block_sha256`. The digests are 64 lowercase hexadecimal
characters; block IDs use the existing `b_` plus 64 lowercase hexadecimal form.
It requires report intent, matching non-null revision_id, v6 and no branch.
Resolve against the exact owned report-document.v1 projection. Caller offsets,
separators, unknown fields and mismatched digests refuse. The shared office
envelope adds `report_target: {descriptor: TARGET, block: EXACT_TEXT}` alongside
the full previous report/source context. Confirmed prepared requests bind both
original bytes and descriptor to current configuration, project, memory and
summary. Original-wire receipt lookup still precedes new admission.

For this operation, run.reply and assistant message content/context are the
actual provider fragment. The artifact independently recomputes exact predecessor
prefix + fragment + suffix using resolved Unicode-code-point spans, then checks
the 128 KiB UTF-8 report limit. No whitespace changes are implicit. Ordinary
reports retain reply == artifact-content. Completed identical replacements retain
a new version; failed/cancelled/unknown runs have no artifact. Empty replacement
refuses. Source lineage remains conversation-owned and inherited; digests do not
verify citation truth.

`pocketchat-office-backup.v3` is the closed v6 envelope, retaining v2 project,
summaries, memory and five-table logical data. Validation reconstructs targets,
prepared context, original fragment messages and assembled artifacts from saved
predecessors. Recomputing an outer digest cannot legalize forged content, foreign
or missing targets or unknown fields. V1/v2 keep their strict original database
version ranges. Restore preserves v6 logical identity to a new directory without
transport credentials or page-tab drafts. To return to an older writer, restore
the verified pre-upgrade v5 backup to a separate directory.

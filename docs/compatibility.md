# Compatibility and deprecation policy (v1.0)

## Explicit Responses profiles

Profiles may set `wire_api` to `responses` for text-only Responses endpoints.
The default `chat` retains Chat Completions. Responses requests use
`POST /responses`, `stream: true`, `store: false`, the complete local text
history as `input`, and no provider tools or remote conversation IDs. CLI and
office use the same configured wire protocol; no protocol probing or fallback
occurs. A stream becomes complete only after `response.completed` with matching
completed text. Failed, incomplete or interrupted streams remain failures.
Request snapshots retain the exact body. Response trace events add the
provider-reported `response_model` and `response_id` when present, separately
from the requested `model`; these fields do not attest underlying identity.

## Additive local office entry (2026-11-14)

`pocketchat web --config FILE --data-dir DIRECTORY [--profile NAME] [--port N]`
is an additive literal-loopback entry. It uses an independent private SQLite
workspace (user_version 2), not a new interpretation of CLI sessions or traces.
Existing commands and stable JSON remain unchanged. Optional `office` dependencies
do not become base-install requirements. Its authenticated browser API is an
internal surface, not a promised general remote API. See
[the complete slice contract](office-web.md).


PocketChat is a CLI-only product. This page is the compatibility promise for
the `v1.0.x` line; it does not promise behavior that is outside the CLI.

## Supported runtime matrix

| Axis | Supported in `v1.0.x` | Verification |
|---|---|---|
| Python | CPython 3.9 and 3.13 | Local 3.13 full suite passed 2026-10-29; local 3.14 also passed; 3.9 remains unverified until a runner reports it |
| Operating system | Linux, macOS, Windows (runtime target) | Current local verification is macOS 3.13/3.14; CI workflow defines the other matrix cells but no remote result is claimed |
| Shell | POSIX shell and PowerShell/`cmd.exe` for ordinary commands | CLI avoids shell-specific parsing; only locally exercised shell paths are verified |
| Provider protocol | OpenAI-compatible `/chat/completions` over HTTP(S) | Stub-backed local HTTP tests; real-route evidence is recorded separately and is not generalized |

Python versions and operating systems not listed above are not claimed for
`v1.0.x`. A new runtime must pass the same full test suite before it is added
to this table.

## Stable CLI surface

The following are stable within `v1.0.x`:

- Command names: `init`, `doctor`, `run`, `chat`, `agent`, `show`, `context`, `tool`, `memory`, `delegate`, `export`,
  `branch`, `checkpoint`, `rewind`, `profile`, `compare`, `replay`, `workspace`,
  `history`, `search`, `diff`, `select`, `index`.
- Exit code classes: `0` success, `1` a run started and failed or was
  cancelled, `2` usage/configuration/refusal before a run.
- JSON envelopes for commands with `--json`: one object on stdout with
  `ok` and `schema_version`; failures put no diagnostic text on stderr for
  the documented JSON paths.
- Artifact references in JSON are workspace-relative unless the command's
  documented exception says otherwise.

Adding a command is an additive minor change. Removing or renaming a command,
changing an exit-code class, or changing the meaning of a documented JSON field
is a breaking change and requires a new major version.

## File formats

The following formats are versioned and readable across `v1.0.x`:

| Artifact | Version key | Rule |
|---|---|---|
| Session | `schema_version: "1"` | Old files remain readable; completed assistant lines may carry additive `tool_context`; unknown newer versions are refused |
| Session writer claim | adjacent `<session>.writer` file | One live host-local owner per explicit canonical session path; ownership is never inferred from PID/TTL and is released only by its holder |
| Trace | Agent Trace Doctor schema `"1"` | Event shape is not silently rewritten |
| Request snapshot | `schema_version: "1"` | Exact body, no headers, hash checked by replay |
| Comparison manifest | `schema_version: "1"` | Exclusive-create index of evidence |
| Selection record | `schema_version: "1"` | One selection per comparison |
| Derived index | `schema_version: "1"` | Disposable; rebuild required when stale |
| Local memory | `schema_version: "pocketchat-memory.v1"` | Explicit records; corrupt/unknown stores refused; never auto-injected |
| Delegation manifest | `schema_version: "pocketchat-delegation.v1"` | Serial bounded children; generated exclusively; no recursive delegation |
| Context projection sidecar | `schema_version: "pocketchat-context-projection.v1"` | Enabled per profile; metadata-only, created exclusively beside request snapshots, bounded to 64 KiB; replay validates its binding when present |
| Task checkpoint context binding | optional `context_bindings` + `task_budget_sha256` | Old checkpoints stay readable; new budget/context modes refuse missing or changed bound artifacts |
| Tool writes | `write_file` event | Explicit allowlist, UTF-8, atomic, overwrite opt-in; no delete/shell/network |
| Automatic tool calls | `read_file` / `write_file` / `memory_search` | Disabled by default; explicit allowlists; bounded calls/results; guard/argument failures return bounded tool results, while I/O, size and budget failures end the run |
| Automatic write tool | `write_file` create-only | Disabled by default; explicit path allowlist; no overwrite/delete |
| Automatic memory tool | `memory_search` read-only | Disabled by default; bounded results; no memory mutation |
| Checkpoint manifest | `schema_version: "pocketchat-checkpoint.v1"` | Boundary digest must match before rewind; unknown versions refused |
| Rewind transaction | `schema_version: "pocketchat-rewind.v1"` | Prepared/completed state records crash recovery; source evidence never rewritten |

Migration means writing a new file beside the old one. Existing evidence is
never rewritten in place. A reader that sees an unknown format version refuses
it and names the version; it never guesses.

## Added in v1.1 (Task Run)

These artifacts are new in v1.1 and are not part of the `v1.0.x` promise above.
They are additive: a v1.0 workspace has none of them, and v1.1 reads such a
workspace unchanged.

| Artifact | Version key | Rule |
|---|---|---|
| Task policy | `schema_version: "pocketchat-task-policy.v1"` | Operator-supplied; closed fields at every level; unknown field or version refused |
| Task record | `schema_version: "pocketchat-task.v1"` | Exclusive-create, append-only through an atomic replace; closed state machine; terminal states cannot restart |
| Task checkpoint binding | `pocketchat-checkpoint.v1` + `task_id` / `step_id` / `policy_sha256` | Three additive fields, all present or all absent; task resume refuses legacy, partial or conflicting bindings |

A task record indexes evidence rather than duplicating it, so its `run_id` and
`checkpoint_id` references stay subject to the trace and checkpoint rules above.

## Deprecation

A deprecation is announced in CHANGELOG and the command manual before removal.
During `v1.0.x`, a deprecated command or field remains functional for at least
one minor release. Removing it requires a major version unless it is required
to close a credential leak, path escape, or evidence-corruption defect; that
exception is documented in the security page and CHANGELOG.

## Out of scope

Web UI, local API, desktop packaging, remote access, account systems,
telemetry, general-purpose tool calling, file access outside the explicit local
tools, code execution, recursive multi-agent orchestration and provider SDK
bundling are not part of the `v1.0.x` compatibility promise.

## Unreleased: additive task acceptance

`task verify`, opt-in `task run --acceptance`, and `task report.acceptance` are
additive. Existing runs without the flag keep their fields and exit meanings;
opt-in runs require execution completion **and** acceptance pass for `ok`/exit 0.
Task execution states and all task policy/record/checkpoint/trace v1 shapes stay
unchanged. Acceptance plans and receipts have separate version keys and unknown
versions fail closed. An old workspace without receipts reports `not_recorded`,
not `passed`. The new verifier needs POSIX descriptor-relative no-follow APIs;
Windows currently refuses with `unsupported_platform`, rather than inheriting
the ordinary CLI's runtime target. These are unreleased source additions, not
retroactive v1.1.0 artifact guarantees. See [task-acceptance.md](task-acceptance.md).

## Unreleased additive memory retrieval core

`pocketchat-memory-retrieval.v1` is an additive offline retrieval surface. The
legacy `memory` commands and default `memory_search` substring behavior are
unchanged. `memory recall --dry-run` is read-only, while automatic recall enters
a request only when layered projection and `memory_recall_enabled` are both
explicitly enabled with a v2 store and workspace id. Fixed tokenization,
admission, ranking, dual excerpt budgets, omission counts and stale-cursor
refusal are documented in [memory-retrieval.md](memory-retrieval.md).

## Unreleased: centralized tool contracts

The `read_file`, `write_file` and `memory_search` provider schemas, trace
hashes, task-policy names and host argument validator now derive from one
closed contract module. Existing payloads remain additive and default-off:
disabled tools stay absent, valid calls keep their documented arguments, and
unknown arguments return a bounded `invalid_arguments` failure before I/O.
Trace `tools[]` still reports all three names with an availability flag and a
per-contract schema hash. See [security.md](security.md).


## Version 1.2 candidate boundary

The candidate file-work interface is additive and opt-in. It keeps the stable
CLI/JSON exit envelopes and the existing `read_file`/create-only `write_file`
tool contracts; a model is not granted immediate apply, undo, confirmation or
grant expansion. The new file-work facade offers only explicitly granted reads
and proposals. Trusted terminal confirmation and a fresh exact undo grant remain
required. `/files cancel` invalidates unconfirmed actions without rewriting applied
receipts. Secure descriptor-dependent operations refuse unsupported runtimes;
ordinary chat remains available. Exact candidate verification and the separate
real-provider/manual artifact requirements are described in [release-1.2.md](release-1.2.md).

Browser workspace schema 2 rejects the unreleased schema-1 development workspace.
Keep the old directory intact and use a fresh directory; no automatic migration
or citation relabeling is performed. Current schema-2 reopen retains all versions.


### Office schema-5 foundation checkpoint

New office directories use schema 5; existing 2/3/4 versions upgrade only through
explicit durable-backup admission. V1 backups retain their original versions;
v2 data-only backups preserve logical identity, summaries and v2 memory without
restoring transport credentials. Older writers must refuse schema 5. Project and
memory CLI operations are additive; legacy memory commands are unchanged. This
checkpoint uses a frozen prepared office context but does not claim complete foundation
acceptance. Secure filesystem operations still refuse unsupported runtimes.

### Unreleased configuration transaction host boundary

Ordinary Windows init and profile commands retain their historical validation,
JSON/exit envelopes and file-write behavior. The POSIX O1 transaction work must
not turn those stable commands into unsupported-platform refusals. Windows
profile replacement retains validated temporary-file replacement; this is an
explicit historical compatibility path, with none of the new POSIX no-follow,
directory pinning, cooperating-lock or revision guarantees.

Protected setup/manager snapshots and transaction writes still refuse hosts
without their required safety capabilities. They never fall back to the Windows
legacy entry points. Existing config reads, manual model selection, ordinary
chat and the line renderer remain available. A protected Windows transaction
backend is not implemented. Actual execution evidence is recorded separately in
[the correction review](review-windows-config-compat-v1.json).

### Unreleased opt-in office block revisions

Fresh directories remain schema 5. Explicit `upgrade --report-revisions` admits
schema 6 only after a validated durable pre-upgrade backup and readback; ordinary
upgrade retains its v5 target. V6 changes the optional report payload/artifact
invariant for exact block replacements, without changing tables, columns, the
CLI JSON envelope or ordinary report reply semantics. Older writers refuse v6;
there is no in-place downgrade. Restore the pre-upgrade v5 backup to a new
directory when returning to older code.

The closed `pocketchat-report-target.v1` descriptor binds an exact saved version,
block ID and body/block SHA-256. Actual provider fragments stay in run/message
receipts; a separate full artifact preserves untouched bytes. Schema 6 uses
`pocketchat-office-backup.v3`; v1/v2 retain their original strict version ranges.
Project instructions, memory, summaries and original-wire recovery work at v5/v6.
Browser and single-command CLI selection are additive; the interactive CLI-state
schema is unchanged. Unknown formats refuse rather than guessing. See
[formats](formats.md#office-exact-block-revision-database-schema-6) and
[the feature contract](review-report-target-revision-v1.json).

### Unreleased opt-in office CSV analyses

Fresh workspaces still use schema 5. Explicit `upgrade --analyses` (browser
**Back up & enable CSV calculations**) admits schema 5 or 6 to schema 7 only
after a validated durable pre-upgrade backup and byte-exact readback. It adds
immutable analysis storage and retains the exact-block revision contract.
Ordinary `upgrade` remains a no-op at 5/6/7/8; `--report-revisions` is a no-op at
6/7/8. Older writers refuse schema 7. Restore the verified pre-upgrade backup
to a new directory to return to older code; there is no in-place downgrade.

CSV preview remains `pocketchat-csv-preview.v1` and works without this opt-in.
Saved calculations use `pocketchat-csv-analysis.v1`; the existing office CLI
JSON envelope and exit-code classes remain unchanged. Fixed recipe fields,
types and chart settings are closed; unsupported versions refuse. Request
IDs bind exact content, and recovery reads the original immutable result
without automatic replay. Schema-seven data-only backups use
`pocketchat-office-backup.v4`; v1/v2/v3 keep their original strict database
version ranges. Archived results remain readable/exportable. See the
[CSV workflow and semantics](office-csv.md) and
[schema-seven format](formats.md#office-csv-analysis-database-schema-7).
Native spreadsheet acceptance is not implied by the reviewed CSV-copy policy.

### Unreleased opt-in report references to saved CSV results

Explicit `upgrade --analysis-reports` (browser **Back up & enable result
references**) admits schema 7 to 8 only after a validated durable v4 backup,
byte-exact readback and directory sync. The upgrade is a no-op on 8. It changes
the semantic report/run invariant without adding tables or columns; fresh
workspaces remain schema 5. CSV calculations and exact-block revisions remain
available on 8. Schema-seven writers refuse 8 without changing its bytes.
There is no in-place downgrade; restore the verified pre-upgrade backup to a
new directory when using older code.

Report-only optional `analysis_refs` uses the closed
`pocketchat-report-analysis-ref.v1` descriptor: exact result ID and input/output
SHA-256. Explicit selection accepts historical owned results, never a latest
alias or caller-supplied table. Active-history and predecessor references are
retained and disclosed before content-bound confirmation. Normalized sources
and results share an eight-item/48 KiB complete-material budget. Foreign,
missing, altered or oversize data refuses without excerpts. Chat/branch
requests cannot carry these report descriptors. The existing office CLI JSON
envelope and exit-code classes remain unchanged.

Saved report, document and manual-review projections retain each exact
version's references; Markdown/Word add result provenance and exact tables
without changing the saved model body. Reports do not embed chart images.
Archived data remains readable/exportable; result/source/report deletion is
unavailable. Data-only `pocketchat-office-backup.v5` admits database 8 only
and validates normalized owned request/result relations and calculations on
backup/restore. V1/v2/v3/v4 retain their original strict version ranges; UI
drafts and transport credentials stay excluded. See
[schema-eight format](formats.md#office-report-analysis-references-database-schema-8)
and the [complete result-to-report workflow](office-csv.md#use-an-exact-saved-result-in-a-report).

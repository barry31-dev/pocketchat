# Deferred web first-use onboarding and configuration plan

2026-12-01 · Deferred web follow-up contract draft · **Not implemented.** Product baseline:
`8017ccb801d420f110be10d4291819198703f21e`. The
[roadmap](chat-office-roadmap.zh-CN.md#45-首次使用引导与配置o1-先行) owns ordering.
This document retains the proposed web first-use behavior and O01–O12 acceptance.
The 2026-12-01 CLI-first decision supersedes its earlier recommendation to do
web setup first. [CLI setup and first chat](cli-first-use.md) now owns O1 and
C01–C12; this web work is a later separately scoped follow-up. O01–O12 keep
their original meanings and are not CLI acceptance or prerequisites.
The development pause remains in effect; this plan does not resume M2 or change
research/sync schedules, the task queue or publication status.

## Goal and decisions

A new user can start without a provider configuration, understand where local
data lives and what leaves the machine, configure one model, obtain a useful
first reply, and close/reopen the workspace without losing their work. A returning
user can inspect or change settings and reopen help without repeating a tour.

The user's “first login” means first local use in this contract. There is no
account registration, password reset, cloud identity, subscription or remote
workspace service. The private launch token authenticates a local browser; the
provider credential authorizes a model request. Neither is an account login.

Three approaches were considered:

| Approach | Decision and reason |
|---|---|
| Extend documentation around manual init/profile/doctor | Retain as the CLI route, but insufficient alone: users cannot reach the current browser without valid configuration and required credentials |
| Add an explicit setup mode to the existing local web entry | **Recommend**: bounded to caller-selected paths, reuses local authentication and office workflows, preserves normal startup semantics |
| Add accounts or a desktop credential/setup service | Exclude: expands identity, secret storage and service boundaries beyond this local feature |

No account system, arbitrary file browser, automatic model discovery/selection,
provider OAuth, secret vault, shell execution, autostart, telemetry, cloud sync,
new model tools or binary document reading is added. Do not access prohibited
sources, including Apple Notes, directly, indirectly or through delegated work.

## Existing foundations and evidence limits

The following are **C / verified by static reading** at the baseline, not runtime
acceptance. Product tests, actual CLI/browser setup, provider calls and target
applications for this plan are **not run**.

| Existing source | What can be reused; what remains missing |
|---|---|
| `pocketchat/cli.py`, `config.py` | init, strict schema validation, env-var credential references, profile list/set/use/remove and validated atomic replacement exist; browser-safe initial creation, concurrent-edit protection and owner activation are not proved by them |
| `pocketchat/doctor.py` | Offline config/profile/credential presence checks; it intentionally proves no endpoint health |
| `pocketchat/office_web.py` | run_web checks configuration and credentials before starting; setup therefore requires an explicit reachable entry, not just a welcome component |
| `pocketchat/office.py`, `office_service.py` | Owner-loaded profile selection, frozen request confirmation, single writer and receipt recovery; selection is not profile authoring or configuration reload |
| `pocketchat/office_store.py`, `office_backup.py` | Private workspace checks, explicit upgrades and backup/new-directory restore; opening a directory is not permission to upgrade, repair or replace it |

Use both lines in the [versioned reference synthesis](chatgpt-claude-reference.zh-CN.md):

| Reference / studied scope | Adopt, adapt or reject | First-use evidence gap and local obligation |
|---|---|---|
| ChatGPT line: M03/M06/M07, R-G-STORE §§2–5, R-G-RUN/R-G-CTX; the recorded Codex-host samples, not consumer web | Adapt durable facts versus projections, and configured identity versus actual execution; S-G-RESUME adds narrow fake-provider receipt reuse | These reports do not establish signup, welcome screens, credential entry or config-write UX; O01–O12 must establish our behavior |
| Claude line: M03/M05/M07, R-C-RESTORE §§2–3 (Code 2.1.316), R-CD-ID §§3–5 (Desktop 4.29.0), S-C-CONFIG (Code 2.1.312) | Adapt saved/selected/effective separation and explicit admission; diagnostics or true booleans do not prove effective permission/health | No verified consumer onboarding, final per-key config precedence or secure key-store flow is supplied; use explicit ownership and local acceptance, not inferred competitor behavior |

These are reused R summaries with their existing report-reading scope and
historical limits. No new research consumption, source revalidation or target
execution is claimed. UI flow and the thresholds below are **project
interpretation / planned**, not observed competitor facts.

## Entry and local authority

Proposed additive command shape, **not available in the baseline**:

```sh
pocketchat web --setup --config ./pocketchat.json --data-dir ./private-office
```

Normal `web`, bare CLI, init, profile and doctor keep their existing arguments,
outputs and refusals. Missing config/credentials in ordinary web startup name
the corrective setup command; they do not silently switch modes. The new setup
mode can serve authenticated guidance before a model is ready. The explicit
setup launch grants only bounded configuration operations on its pinned config
target and ordinary operations in its pinned workspace. It grants no arbitrary
host reads, directory search, command execution or authority from model output.

1. The user names the workspace and config file at launch. Show both locally,
   explain histories/material copies/exports and local-versus-provider handling,
   then explicitly create a new workspace or open the existing one. Defer office
   store construction until this choice: setup must be reachable without silently
   creating a database. Keep draft setup fields in memory until explicit save.
2. Reject unsafe paths, symlinks, insufficient privacy/permissions, unknown
   workspace versions or a live conflicting owner before mutation. If another
   owner exists, offer its existing authenticated connection route; do not steal
   its lock, expose its token or launch a second writer. Unavailable native
   connection capability retains its current explicit refusal.
3. Preserve literal-loopback binding, private token bootstrap, Host/Origin/CSRF
   checks, cookie/token separation, CSP and no-store/no-access-log behavior.
   A pre-workspace setup session needs its own in-memory authenticated launch
   context; it must not publish fake workspace discovery or bypass admission.
   Bind to the verified workspace identity before enabling office operations.
4. Create a new schema-2 config only on explicit save. Open valid existing
   configuration without rewriting it. Invalid existing config is a repair
   screen with writes disabled, not an overwrite invitation. Schema 1 remains
   readable but not editable by setup; explain existing CLI options or restarting
   with a separately created schema-2 target. No implicit migration or init force.
5. Existing workspaces keep their explicit verified-backup upgrade/restore
   rules. Users can leave setup and return; a fresh launch token is obtained
   from the local launcher after expiry/restart, not from a cloud sign-in.

Creating a workspace and saving config are separate effects. If the second
fails, show the existing workspace and its status; do not delete it as rollback
or claim that setup made no changes. Leaving before either action writes neither.

## Configuration and activation

The basic form offers an existing profile or a manual OpenAI-compatible endpoint,
model ID, profile name, credential-required choice and credential **environment
variable name**. Use existing validators and office endpoint restrictions. Do
not accept URL credentials/query/fragment or raw secret fields. Disclose HTTP
versus HTTPS and the actual destination; use HTTPS for remote examples. Local
router selection is explicit; no localhost/network scans or upstream-key import.
The router owns its upstream credentials. No-key mode never implies free use.

Advanced controls expose existing bounded timeout/context/token/price settings
without inventing model capacities or prices. Preserve unedited raw config keys
and other profiles; do not serialize the office's stripped runtime projection
over the user's full configuration. Changing the current owner profile and
changing the file's default profile are distinct explicit actions. Legacy tool
options stay unavailable in the office entry.

No secret is entered in a browser form, command argument, config, guide state,
trace, export or backup. Show credential name and present/missing only. Provide
English macOS/Linux and Windows shell instructions for setting it outside the
product without asking the user to paste its value into diagnostics. Browser
JavaScript cannot set the owner process's environment. Terminal changes after
launch require restarting from the configured environment; checking again in
the old process must not claim to have imported them. Do not edit shell startup
files, read other apps' credentials or add a new secret store.

Saving reuses whole-document validation and atomic replacement, adding a shared
per-config writer lock and expected-file digest across **all** config writers,
including CLI profile edits and setup instances in different workspaces. Read,
validate and replace under that lock; a stale draft fails closed. Initial
creation is exclusive. Refuse replaced/non-regular/link targets and unsafe parent
changes. Unsupported safe-write capability gives a named refusal. Existing
atomic replacement alone is not a proof of concurrent-edit safety.

Before replacing an existing config, retain one private exact previous version,
then write and read back the new file. Never log its full contents. A readback
failure shows **save outcome unknown** with a read-only recovery action; no
blind retry or automatic overwrite. A rejected candidate leaves old bytes and
loaded runtime unchanged. Restore of the previous config is another explicit
validated write, not history deletion.

Apply is a separate owner operation after saved readback: revalidate the exact
saved digest and credential visibility, wait for active workers to exit, then
atomically swap the owner-loaded profiles. Saving may succeed while activation
is refused; keep the previous effective config and show restart/retry steps.
Changing effective config revokes old request confirmations; old receipts retain
their original provider/model. External file edits do not silently reload the
owner. A token/private path is never copied into shareable diagnostics.

## Guidance, readiness and the first useful result

Keep these dimensions visible separately; do not persist a universal ready flag:

| Dimension | Meaning and invalidation |
|---|---|
| Guidance | Not started, in progress, skipped or completed; dismissal is not model readiness |
| Workspace | Not selected, open, blocked or upgrade required; derive from actual owner/store |
| Config | Unsaved draft, saved/read back, changed on disk or save outcome unknown |
| Runtime | No loaded model, active revision or saved revision pending activation; inspect actual owner |
| Credential | Required/present, missing or not required in the owner environment; never authentication success |
| Connection | Not tested, in progress, completed, failed, stopping or unknown; bind result to request/config revision and observation time |

Offline check reuses doctor plus workspace/office-specific validation with no
network, provider call, installation or model discovery. Preserve doctor's
existing JSON semantics; expose richer setup state separately. A missing optional
DOCX/PDF dependency does not block ordinary chat or existing Markdown output.

An optional **Test connection** shows destination, profile/model, exact fixed
synthetic prompt, no user files/history, configured bounds and possible cost
before normal content-bound confirmation. It creates an identifiable connection-
check conversation and durable request receipt, uses at most one provider attempt
with no fallback/retry, and never runs on open/save/profile selection. It uses
the existing transport limits and execution slot; Stop has ordinary cancellation
semantics. A normal first conversation may replace this test, avoiding two calls.
Success means that request completed at that time, not future availability,
model quality or independently verified remote model identity. Unknown prices
and unreported usage remain unknown. Configuration changes invalidate the current
health badge while keeping old test history.

Offer a short editable sample question and an optional office example using
built-in synthetic plain text: select material, preview exactly what is sent,
create a short report, copy it or export its exact Markdown version. Neither
example is auto-sent or silently imported. Existing material limits, confirmation
and version/export contracts apply. No DOCX/PDF prerequisite, new template engine
or tutorial-only provider path. A first reply is complete only after the durable
receipt is completed; partial output stays labeled. Preserve it across refresh,
CLI/browser continuation and service restart.

Use a short stepper with Back, Skip for now and Reopen setup/settings; preserve
the already completed actions when going back. Required send prerequisites remain
enforced after Skip. Returning users go to their last ordinary workspace view,
with a targeted actionable banner for broken readiness; new guide versions do
not force a tour. All chrome/help strings are English; user text is unchanged.
Provide keyboard navigation, visible focus, labeled fields and inline errors,
announced async status and narrow-window layout; do not move focus on every stream
delta or rely on color alone.

## Failure, recovery and data lifecycle

| Situation | Required user outcome |
|---|---|
| Missing env value, invalid endpoint/model or offline network | Separate local validation from provider refusal; show the failed step and corrective action, preserving saved/effective states and draft |
| Authentication, rate limit, timeout or provider error | Bounded redacted category and request receipt; no raw headers/provider body or secret echo; no automatic retry/fallback |
| Lost response, refresh, stop/completion race or restart | Look up original request ID; reuse recorded result, show unknown when unresolved; a new explicit retry uses a new ID only after the user sees the uncertainty and possible duplicate cost |
| Concurrent edit, external replacement, disk full or activation failure | Show what was saved versus loaded; keep prior effective config, detect stale writes, preserve recoverable previous file and retry only after readback |
| Active work while changing settings | Refuse activation until worker exit; retain existing request identity and its confirmation/receipt rules |
| Workspace mismatch, bad backup or old schema | No silent switch, deletion or upgrade; use existing backed-up upgrade/new-directory restore and preserve old data |
| Cancel/skip/close midway | Discard unsaved in-memory fields; retain explicit saved configuration, workspace and completed requests, with an accurate list of effects |

Persist only versioned per-workspace guidance metadata (guide version and
skipped/completed choice) in a new private `office-onboarding.json` sidecar using
bounded/no-follow atomic writes. No credential, launch token, config document,
connection-health cache or unsaved draft belongs there. Do not modify the office
database schema just for tutorial progress. Sidecar damage resets guidance with
an explanatory notice; it never repairs/replaces product data or blocks history.

Office data-only backup excludes guide state, config files/previous-version copy,
credentials and transport identities. After restore or opening a different
workspace, derive readiness again and offer local configuration; do not call
providers automatically. Resetting the guide removes only its own metadata.
Deleting a test conversation follows existing archive/lifecycle semantics; it
does not retract provider sends, delete exports/backups or erase billing.

## Acceptance contract

All O01–O12 below are **planned / not run**. They supplement A01–A14 and
OF01–OF10 without renumbering or declaring them newly passed. Before implementing
each changed behavior, observe its discriminating red test.

| ID | Completion check | Matching evidence |
|---|---|---|
| O01 | Empty config and unset credential still reach authenticated explicit setup; ordinary web keeps refusal and useful next action; cancel before create/save writes neither file nor DB | Real CLI process and HTTP/browser, temp filesystem before/after |
| O02 | New/private and existing workspace choices are explicit; symlink/privacy/owner/unsupported-schema refusals preserve data; opening does not auto-upgrade | Real filesystem/owner process; refused platform capability recorded separately |
| O03 | Reuse valid existing profile or create one non-secret profile; strict office URL/schema checks; raw key/unknown fields rejected without echo; other profile/default choices survive | Shared config tests plus real setup/CLI operations; secret sentinel absent from outputs |
| O04 | Save/readback/activation are separate; stale UI or CLI writer cannot overwrite newer config; crash/write/readback/activation faults preserve documented bytes and runtime, with explicit recovery | Two writers including distinct workspaces, injected failures, real files and owner inspection |
| O05 | Missing/present/no-key states reflect owner environment only; new terminal env requires restart; config/bootstrap tokens never appear in trace/backup/guide/diagnostics | Process-environment boundary and synthetic secret/token sentinels; no real credentials |
| O06 | Offline checks, opening, saving, selecting, going Back and skipping perform zero provider/network requests; optional format dependencies do not gate chat | Socket/provider spies and actual offline adapter route |
| O07 | Explicit fixed-sample connection check sends exactly previewed payload once, pins revision and durable receipt; first chat can replace it; changed config invalidates current health | Loopback fake provider, HTTP/browser and real CLI; actual payload/request count |
| O08 | Auth/rate-limit/timeout/malformed response, stop/completed race and lost receipt are distinct, redacted and recoverable; refresh/restart does not replay or free an active slot early | Controlled fake provider faults, real processes and saved receipts |
| O09 | A new user completes a first question, copies reply and reopens it; optional synthetic-text report can preview/send/export its exact MD version; both clients see the same results | Actual browser actions and CLI subprocess, export content and restart readback; fake provider scope explicit |
| O10 | Skip/reopen/back work; old users avoid forced tours; broken guide sidecar preserves data; settings change revokes old confirmation but leaves historical receipts untouched | Browser/CLI transitions, corrupted sidecar, mismatched workspace and existing-history fixture |
| O11 | Keyboard-only route, focus/labels/error/status, long values and narrow viewport remain usable; English chrome; no secret in DOM/storage/logs; cross-origin/CSRF/path-swap attempts refuse | Actual browser with secret sentinels, HTTP admission tests and scoped manual accessibility inspection |
| O12 | Backup/restore excludes credentials/config/guide/transport state, restores actual history, recomputes readiness without calls; legacy CLI/profile/doctor contracts still hold | Existing backup/compatibility tests plus new setup process journey; per-platform results explicit |

No real provider is needed for deterministic implementation acceptance. Actual
provider authentication/quality, human first-use usability, OS-specific shell
instructions and cross-platform success require their own recorded runs; absent
runs stay **not run**, not inherited from fake providers or CI. Configuration
validation, request health, useful output, reviewed integration and publication
are separate conclusions.

## Implementation handoff, budget and rollback

The deferred web follow-up is one complete user outcome with three checkpoints,
not three delivered features. Do not implement it as part of CLI O1. After an
explicit development-resume instruction, narrow and reserve the write scope
before coding. Proposed ownership map:

| Checkpoint | Files and responsibilities | Red-first targets / exit |
|---|---|---|
| Reachable setup | `pocketchat/cli.py`, `office_web.py`, new `office_setup.py`; authenticated pre-workspace lifecycle and fixed targets | Extend `tests/test_office_web.py`, add `tests/test_office_setup.py`; O01/O02 and setup admission from O11 |
| Save and activate | `config.py`, `office_setup.py`, `office.py`, `office_service.py`, necessary CLI profile write call sites; one lock/validation path, owner revision and transient readiness | Extend `tests/test_profile_admin.py`, `test_profiles.py`, `test_doctor.py`, `test_office_service.py`; O03–O06 and concurrent-writer portions of O10 |
| First task and recovery | `office_static/index.html`, `app.js`, `style.css`, setup adapter and `office_cli.py`; new `tests/office_setup_browser.cjs` plus existing office/backup/CLI tests | O07–O12 through actual UI, CLI, files and fake provider; all preceding checks are reused unless changes require rerun |

Keep shared setup policy in the focused new module; do not rewrite the existing
large CLI/service files or Session. Update README/Chinese counterpart, both CLI
docs and relevant security/office/format docs with actual implemented commands,
new metadata format and recovery steps. Add no pretend API/code implementation
to this planning change.

Each checkpoint gets one bounded engineering window, at most 120 minutes per
continuation, with actual evidence and remaining scope recorded; this is a stop
budget, not a three-window delivery promise or scheduled automation. If a safe
config-write or pre-workspace auth boundary cannot be demonstrated, leave the
new entry disabled and the web follow-up **not done**; do not reduce its
protection to complete the tour. The independent review covers the complete slice.

Evidence goes in the implementation review record/handover with exact candidate,
environment, commands, exit codes and O-ID results; synthetic inputs stay in
tests and private runtime receipts stay outside Git. The current planning review
is [separate](review-office-first-use-plan-v1.json).

Rollback disables/removes the additive setup entry through a normal revert.
Preserve saved valid configs, their previous copy and workspaces. Existing launch
and CLI routes remain usable; never downgrade a workspace or delete history to
roll back a guide. Removing tutorial state is an explicit separate local action.

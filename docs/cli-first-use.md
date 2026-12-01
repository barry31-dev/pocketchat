# CLI setup and the first usable conversation

2026-12-01 · O1 design v1 · **Implemented local source candidate; acceptance is scoped below.** Original design baseline:
`918d6ad448206d532e9fb984bd79d85001ad8f96`. The
[roadmap](chat-office-roadmap.zh-CN.md#45-首次使用引导与配置o1-先行) owns ordering.
This document owns the proposed CLI behavior and C01–C12 acceptance. It replaces
the browser-first choice for O1; [the earlier web plan](office-first-use.md) and
its O01–O12 remain deferred, with their original meanings. M2 remains paused.
The maintainer subsequently authorized manual CLI development. Actual checks,
review findings and remaining gaps are recorded in the
[implementation handover](handovers/2026-12-01-cli-first-use-implementation.md)
and [implementation review](review-cli-first-use-implementation-v1.json).
The original planning review covers its historical documentation candidate only.

## Smallest complete outcome

From an empty configuration, a user can configure an OpenAI-compatible service
without editing JSON, send a question, read a completed reply, exit, and resume
the same conversation on the next launch. They can return to settings, change
the saved configuration or switch models, and tell a temporary choice from the
startup default. Ordinary CLI chat does not require an office workspace, browser
server, optional document dependency or tutorial database.

Three approaches were considered:

| Approach | Decision |
|---|---|
| Put a thin terminal flow over existing profile/config/Session functions | **Recommend.** Resolves the immediate task with one configuration authority and no new runtime |
| Implement the previous browser setup first | Defer. Pre-workspace authentication, owner activation and browser forms are extra dependencies for basic CLI chat |
| Build a provider catalog, account login or credential store | Exclude. Manual endpoint/model input plus existing environment variables already covers the first task |

The first package includes setup, basic profile add/edit/list/remove/default
management, temporary model selection, offline status and first-chat recovery.
Reading a service's model list and a dedicated connection-test action come after
this basic loop; the first ordinary question supplies its first network check.
They are not hidden prerequisites or automatic requests. Web reuse follows the
CLI foundation and retains a separate contract. The planning change itself did
not authorize implementation; the later explicit development instruction did.

## Foundations and references

These are **C / verified by static reading**, confined to the baseline. No
product, provider, competitor or shell-instruction acceptance was run.

| Source | Reuse and concrete gap |
|---|---|
| `cli.py`: `_agent_config_path`, `_cmd_agent`, `_cmd_profile*` | Existing bare/agent entry, explicit config paths, profile management and default selection; no `setup` command or missing-config interactive route |
| `config.py`: `read_config_document`, `upsert_profile`, `set_default_profile`, `remove_profile`, `write_config_document` | Schema-2 validation and atomic replacement. `upsert_profile` replaces one whole record: an editor must merge changed basic fields into the raw record first. Atomic replace alone does not prevent stale edits |
| `agent.py`: `AgentState`, `apply_command`; `tui.py`: `AgentTUI.run_command`, model picker | `/model <profile>` is a temporary configured-profile selection. `/status` lacks endpoint/default/credential facts; `/config` and manual model-ID switching are absent |
| `doctor.py`: `diagnose`; `provider.py` | Offline presence checks and bounded provider error categories; presence is not successful authentication and HTTP 404 alone does not prove a missing model |
| `Session`, `sessions.py`, existing agent/TUI tests | Existing turn/session/trace paths and restart history; preserve them rather than introduce office storage into CLI chat |

Both research lines remain relevant through the existing
[versioned synthesis](chatgpt-claude-reference.zh-CN.md):

| Reference and limit | Decision and local obligation |
|---|---|
| ChatGPT line: M03/M06/M07, R-G-STORE §§2–5 and R-G-RUN/R-G-CTX; recorded Codex-host samples, not consumer web onboarding | Adapt saved versus effective facts, request identity and durable history. These do not establish setup UX; C01–C12 must establish our behavior |
| Claude line: M03/M05/M07, R-C-RESTORE §§2–3 (Code 2.1.316), R-CD-ID §§3–5 (Desktop 4.29.0), S-C-CONFIG (Code 2.1.312) | Adapt explicit selection and activation, resume original history, and separate diagnostic success from effective permission/health. No inferred per-key precedence or credential-store implementation |

The R summaries are reused with their existing limits; original reports and
targets were not revalidated. Public CLI docs are supplementary D evidence,
not reverse-engineering results or proof that PocketChat supports the same
authentication methods.

| Public reference | Observation and decision |
|---|---|
| [Codex CLI](https://learn.chatgpt.com/docs/codex/cli) | D / page reading verified, 2026-12-01: first launch offers sign-in methods before the first task. Adapt an actionable next step; do not import account login |
| [Claude Code quickstart](https://code.claude.com/docs/en/quickstart) and [model configuration](https://code.claude.com/docs/en/model-config) | D / page reading verified, 2026-12-01: authentication can be revisited; the documented interactive picker distinguishes saved defaults from session-only choices. Adapt the explicit scope distinction, retain our existing temporary `/model <profile>` meaning |
| [Gemini CLI authentication](https://geminicli.com/docs/get-started/authentication/) | D / page reading verified, 2026-12-01: distinguish authentication methods. Our first version admits an environment-variable reference or explicit no-credential service, without Google login. The user-supplied `/settings` behavior is not independently verified here |
| [OpenCode providers](https://opencode.ai/docs/providers/) and [models](https://opencode.ai/docs/models/) | D / page reading verified, 2026-12-01: connect the provider before selecting its model; a session model choice does not rewrite configuration. Adapt the two-step flow; do not copy its credential persistence |

Only these narrow observations are used. Competitor execution is **not run**;
model names, subscription terms and unrelated page claims are not design inputs.

## Entry points and short flow

These additive commands were unavailable at the original baseline. They are now
implemented in the local source candidate; their scoped verification and limits
are recorded separately. Existing command meanings remain compatible.

```text
pocketchat setup [--config FILE]
  Choose: OpenAI-compatible API / Local server or router / Existing configuration
  Base URL
  Credential: environment variable name / service requires no credential
  Model ID: enter manually
  Profile name
  Review destination, credential presence and startup-default choice
  Save
  Start chat / Return to terminal
```

1. Explicit `setup` requires interactive stdin and stdout. For setup or a
   missing-config startup, non-interactive, piped or quiet input never launches
   a wizard: exit with usage/refusal class 2 and show the explicit setup command.
   Valid-config non-interactive/quiet runs retain their existing behavior.
   Preserve `run`, `chat`, profile and doctor JSON/output contracts.
2. Bare `pocketchat` and `pocketchat agent` use valid existing configuration
   immediately. Only a missing config at a trusted interactive entry offers
   `No configuration found. Run setup now? [Y/n]`. Invalid config receives an
   actionable refusal; never overwrite it with a template or silently use
   another endpoint. A missing key offers environment instructions or explicit
   settings, without automatic network traffic.
3. Resolve the config once through the existing agent precedence: explicit
   `--config`, local `pocketchat.json`, then the existing agent-only user-config
   fallback. Show the exact local target and its provenance before edits. Do
   not change other commands' local-only lookup or introduce a global pointer.
   `/config` always targets the running agent's pinned file. To use another file,
   show the corresponding explicit `--config` launch command.
4. Existing configuration means profiles in that selected PocketChat file, not
   scanning another application's settings. A valid schema-1 file can still be
   used for chat; editing requires creating a separate schema-2 target through
   setup. Keep the original file untouched; no implicit migration.
   Choosing service 3 while adding a profile returns to that file's manager.
   If the selected target is absent, setup explains how to cancel and reopen
   with `pocketchat setup --config FILE` for an existing PocketChat file.
5. API and local/router choices share one profile representation. Ask for an
   explicit endpoint, preserve its API prefix, explain HTTP versus HTTPS, and
   reject embedded URL credentials/query/fragment in the new editor. No probing
   ports, fetching model lists or choosing a provider in the background. The
   router owns its upstream configuration and keys.
6. Show Back and Cancel at every unsaved step. Keep the draft in memory; do not
   create a template, directory, trace, session or office DB before the relevant
   explicit save/send. A pre-save cancel or EOF leaves no persistent effects
   and returns class 2. After save, state what was saved even if chat is skipped
   or cannot start; a completed save returns 0 when the user returns to terminal.
   Declining Save returns to the last draft field with its values retained,
   including the startup-default choice; `/cancel` discards it. See the
   [navigation maintenance contract](cli-setup-navigation.md) and its evidence.

The first new file has exactly one real user-named profile, which must be its
default for schema validity; explain this in the review instead of offering an
impossible no-default choice. Adding subsequent profiles does not change the
startup default unless explicitly selected. Do not write example/demo profiles.

## Credentials and first chat

Ask for the environment variable **name**, never the secret value. Display
`present`, `missing` or `not required`, not a masked or partial key. Explicit
no-key selection writes the existing `requires_api_key=false`; it does not mean
free usage or successful authentication. The setup flow must support no-key
profiles even though the current `profile set` arguments require an env name.

If a required variable is missing, offer non-secret POSIX-shell and PowerShell
instructions for setting it outside the product, then a concrete relaunch
command with the same config and session. Saved configuration can remain
complete while chat readiness is blocked. An already running PocketChat process
does not inherit later parent-shell environment changes: instruct exit/relaunch;
do not claim a recheck obtained the new value. Never edit shell startup files or read
other applications' credentials. Shell examples require their own platform
verification before being labeled verified.

After save/readback and offline readiness, offer chat in the same CLI process
using the existing agent/Session path, the exact selected config and the existing
named-session convention. Show config/profile/model, session name, session/trace
locations and a harmless editable sample question. The user must submit it;
nothing is automatically sent. A reply is complete only on the existing
completed terminal result, not on the first text delta. The first completed
reply shows `/model`, `/config`, `/status`, `/session <name>` and `/exit`, plus
the exact next-launch command for this config/session and working directory.

The default remains the existing local `main` session behavior. Reopening from
the same directory resumes its history; an explicit config path alone does not
make sessions global across directories. Creating/editing/removing a profile
never deletes sessions, traces or old request snapshots. Profile removal may
prevent reusing that provider, but does not make recorded replies disappear.

## Revisit, manage and switch

`/config` and `pocketchat setup` use the same bounded terminal interaction code.
The latter has no live current-session selection; the former shows it alongside
the startup default. Reuse the existing TUI shell/model picker and its plain
terminal fallback; add no second full-screen application or dependency.

| User action | Exact proposed effect |
|---|---|
| View configuration | List profile name, model, endpoint, credential name/status, and separate current/default markers; zero writes or requests |
| Add profile | Collect only basic fields and save one valid record; never change another record |
| Edit profile | Prefill basic fields; blank/Keep retains the existing value. Merge changed fields into the raw profile; preserve every untouched advanced setting, other profile and root setting. Reject unknown schema fields rather than copying an unvalidated document |
| Remove profile | Require explicit confirmation; refuse the current profile, startup default, last profile or a referenced fallback until the relevant selection/reference has been changed. Preserve saved history |
| Set startup default | Explicitly update `default_profile` through the existing config layer; this does not switch the current conversation |
| Use saved profile now | Explicitly load the selected saved revision for future turns when idle; leave startup default unchanged |
| `/model <profile>` | Preserve existing syntax and temporary scope; select that profile for future turns in this process |
| `/model` | Offer existing profiles and a manual model-ID choice; plain fallback offers numbered/text choices with the same semantics |
| `/model --id <model-id>` | Proposed unambiguous addition: temporarily override only the current profile's model ID. No guessing whether a bare argument is a profile or a model |

A manual model override inherits the selected endpoint/credential and unchanged
run limits, is cleared by selecting another profile, and never rewrites the
config. To keep it for later launches, explicitly edit or add a saved profile
in `/config`, then select the startup default if wanted. Do not silently
overwrite the current profile when a user only changes the conversation model.

Saving an edited current profile does not silently replace the loaded runtime.
Offer `Use saved settings for future turns` separately and revalidate before
applying. Settings mutations/model switches are refused until any active worker
has exited; existing request identity, partial output and history stay intact.
An explicit apply refreshes the runtime profile map and invalidates cached
next-turn/session configuration through the existing lifecycle. No Session
rewrite, new persistence format or live office-owner reload is part of O1.

`/status` keeps its existing facts and adds current config/provenance, current
profile, effective model/temporary override, startup default, sanitized endpoint,
credential requirement/presence and saved-versus-loaded state. It performs zero
network requests. Report connection as not tested or the last actually observed
turn result bound to its config/model; changed settings cannot retain a current
success claim. A present key, successful save and completed request are separate
facts. Keep legacy machine-readable doctor/profile contracts unchanged.

## Safe writes and actionable failures

Keep parsing, validation, add/remove/default semantics and atomic replacement in
`config.py`. The terminal flow does not serialize the normalized runtime
projection over the raw document. Add only the missing edit-preservation and
exclusive-create/stale-edit protection to that existing layer; do not create
another config store. Initial creation is explicit and exclusive.

Use a per-target lock for setup and existing in-product profile writers, and
compare the originally read bytes/digest before replacement. Coordinate the
existing init writer on that target without changing its explicit `--force`
meaning. Refuse unsafe/link/non-regular targets and unsupported safe writes.
This coordinates cooperating writers; it is not a claim that arbitrary external
editors follow our lock. Recheck identity/content immediately before commit;
detect stale external edits in the tested windows, and document that limit.

Validate the complete candidate before replacement, preserve existing mode and
untouched fields, then read back. A validation/conflict/write refusal preserves
old bytes and runtime. A post-replace readback failure reports save outcome
unknown and blocks apply until a read-only check resolves it; no blind retry.
Do not log config contents. No guide-progress file, new secret store, history
migration, saved health flag or office schema is needed.

| Failure | Required next step |
|---|---|
| Missing/empty credential | Name only the variable; show external setup and same-target restart steps |
| Invalid endpoint, profile name, model ID or config | Return to the specific field or refuse the invalid existing file; keep the draft/old bytes |
| Auth refusal | Ask the user to check the configured variable and endpoint permissions; never echo headers or secret values |
| Explicit model-not-found response | Return to model entry. Classify this only from an admitted structured provider code, not generic HTTP 404 |
| HTTP 404 without model evidence | Explain endpoint/path or model may be wrong; do not claim one cause is verified |
| Timeout, network/DNS refusal, rate limit, malformed response | Distinct bounded/redacted category and next action using existing transport facts; settings remain available after the failed interactive turn |
| Stop, interruption, lost result or restart | Preserve terminal/partial/unknown states and existing trace/session recovery. Do not auto-resend an uncertain or completed prompt |
| Concurrent edit, disk failure or readback uncertainty | Name save versus apply outcome, preserve the prior runtime, reread before an explicit retry |

New profiles keep existing one-attempt/no-fallback defaults; the first question
does not quietly retry or switch providers. Preserve existing advanced retry
settings when editing an old profile and disclose their effective bounds; do
not change their compatibility semantics in the name of onboarding. Keep the
interactive UI usable for correction; non-interactive execution keeps its
existing exit classes. All new product prompts/help are English.

## Acceptance contract

The table defines the CLI completion checks. Per-ID local results and remaining
unverified scope are recorded in the implementation review; automated fixtures
do not establish human usability, real-provider quality or other-platform success.
These additions do not rename or pass A01–A14, OF01–OF10 or deferred web
O01–O12. Observe a discriminating red test before each implementation change.

| ID | Completion check | Evidence required at implementation |
|---|---|---|
| C01 | Empty config reaches trusted terminal setup from the explicit and missing-config entries; pre-save cancel creates no config/session/trace/DB; pipe/quiet/JSON never prompts | Real subprocess/PTY and filesystem before/after; exit classes |
| C02 | API, local no-key and existing-profile paths work without an office workspace; exact target/provenance and schema-1 read-only use are correct; explicit missing targets never fall back | Isolated HOME/cwd subprocess fixtures; config bytes, no workspace artifacts |
| C03 | Save one usable profile, add/edit/list/remove profiles and set default; editing preserves raw advanced/root/other-profile fields; blocked deletion changes nothing | Existing config/profile tests plus new terminal interactions and byte checks |
| C04 | Initial creation is exclusive; stale setup/profile/init writers refuse; invalid candidate, link and disk/readback failures report correct saved/loaded outcomes | Cooperating process races and bounded external-edit injections; real files |
| C05 | Required/present/missing/no-key are accurate; secret sentinels never appear in prompts/config/errors/session/trace; parent-env changes require restart | Process environment fixtures and captured artifacts; no real key |
| C06 | Setup/open/save/list/status/selection/cancel cause zero provider requests; first question is submitted explicitly using the exact chosen endpoint/model | Socket spy and loopback fake-provider request counts/payloads |
| C07 | Both TUI and line fallback revisit the same manager; `/model <profile>` and manual ID are temporary; save-default changes only next-launch default; active work blocks changes | Agent/controller/PTY fixtures, effective next-turn snapshot and unchanged config checks |
| C08 | Status distinguishes current/default, configured/effective/manual model, endpoint, credential and saved/loaded/tested facts; edits invalidate current success claim | Status rendering/state tests, stale revision fixture and zero-network spy |
| C09 | From no config, user saves, asks, reads completed reply, exits and resumes the same named history on a fresh process; first-success hints identify the exact continuation route | Real subprocess/PTY journey plus fake provider and actual session/trace readback |
| C10 | Auth/model/not-found/404/network/timeout/rate-limit/malformed failures offer truthful next actions; failed interactive turns return to correction; stop/restart never auto-replays | Controlled fake-provider faults, terminal transitions and request-count/history inspection |
| C11 | Keyboard-only setup, Back/Cancel/EOF, long values, TUI/plain fallback and English prompts are usable; config/profile/doctor JSON and legacy launch behavior remain compatible | Targeted terminal/CLI compatibility checks; platform results recorded individually |
| C12 | Removing/editing config never removes history; saved-before-cancel remains explicit; return with missing credentials retains history; docs explain scope, restart and data paths | Existing-history fixtures and process restart; README/Chinese counterpart and both CLI manuals |

Fake providers establish wiring and recovery only. Actual provider authentication,
model quality, human first-use usability, OS shell examples and other platforms
need their own recorded runs. Their status remains **not run** until observed.
Do not require a paid/real provider call to perform deterministic development.

## Ordered engineering handoff

This feature design was not itself permission to implement or a promise of
completion dates. The later explicit resume produced the linked implementation
contract and review record, reserving files before production edits.
Keep this one user outcome with four internal checkpoints:

| Checkpoint | Bounded responsibilities and likely files | Exit |
|---|---|---|
| 1. Setup and save | New `pocketchat/cli_setup.py`; targeted `cli.py` parser/startup/init and `config.py` helpers; new `tests/test_cli_setup.py`, existing `tests/test_profile_admin.py` | C01–C06 through save; setup can return an explicit same-target chat route |
| 2. Revisit and model/state | Same manager; targeted `agent.py`/`tui.py`/`cli.py` wiring; extend `tests/test_agent.py` and `tests/test_profile_admin.py` | Basic CRUD and C07–C08; do not relabel this alone as delivered O1 |
| 3. First question and recovery | Existing Session/transport adapters; only needed interactive error-loop changes; focused agent/provider tests and a process journey in `tests/test_cli_setup.py` | C09–C12 plus newly affected cancellation/legacy cases |
| 4. User documentation and complete acceptance | `README.md`, `README.zh-CN.md`, `docs/cli.md`, `docs/cli.zh-CN.md`, affected security/format descriptions only; implementation review/handover | All required C-IDs have explicit results, proportional independent review and actual integration evidence |

No large CLI/TUI/Session refactor, provider registry, OAuth, model catalog,
automatic selection, memory, tools, shell execution or background work. A file
outside the reserved scope requires an explicit scope adjustment in the review
record. Keep existing schemas and storage unless an observed blocker is recorded.

After this loop, add optional explicit model-list reading (manual fallback on
failure) and connection testing (destination/payload/cost disclosure, bounded
single attempt and no automatic retry); then adapt the shared policy for web.
They need their own contracts and do not reopen or silently enlarge C01–C12.

Budget: one planning pass plus necessary review corrections now. Future
engineering uses one checkpoint at a time and at most 120 minutes per
continuation; an overrun records not done and the concrete blocker rather than
adding scope or claiming the user loop complete. This is not a schedule change.

Evidence: exact candidate, environment, red/green commands and exit codes, C-ID
results and limitations in the implementation review/handover; private runtime
artifacts stay out of Git. The
[planning review](review-cli-first-use-plan-v1.json) covers documentation only.

Rollback: a normal reviewed revert removes the additive CLI entries and restores
prior interactive behavior. Keep schema-2 configs, sessions and traces usable by
the existing commands; never delete history, rewrite evidence, downgrade an
office workspace or change credentials to roll back the guide. Publication
status remains solely in the [release ledger](release-ledger.md).

# CLI setup navigation and draft recovery

2026-12-01. Maintenance contract under the existing CLI O1 direction and
AGENTS.md routine slice delegation. Base: `ca1b0110f0756bf10596b64ea61e9df40ccd2359`.

## Result and scope

Make every advertised setup service choice usable. Choosing **Existing
configuration** while adding a profile returns to the selected file's profile
manager. When the selected target is absent, explain that the user must choose
their existing PocketChat file with `setup --config FILE`; retain the service
choice and permit Back/Cancel. Never discover other applications' settings or
silently change the pinned target.

If the user declines Save, keep the in-memory draft and return to its last
editable field. Back at review has the same draft-preserving behavior. Editing
an existing profile and adding the first/subsequent profile share this rule.
Only explicit Save writes; explicit Use/Start chat still controls activation.
Cancel/EOF discard an unsaved draft and retain the original file and history.

Alternatives: remove the existing-configuration choice (smaller but loses the
planned route); add arbitrary file selection inside setup (widens config
authority); reuse the pinned file's manager and explain a missing target
(selected). Draft recovery reuses the existing Back seed rather than adding
persistent drafts or a second configuration editor.

Exclusions: model discovery/testing, web setup, P2 parsing, schema/config/history
migration, automation/lease changes, provider requests and publication.
P2 remains not done: the existing native guard observations do not establish
production peak-memory enforcement or arbitrary-parser isolation.

Exclusive writes: `pocketchat/cli_setup.py`, `tests/test_cli_setup.py`,
`tests/test_cli_setup_pty.py`, `docs/cli-first-use.md`, this document,
`docs/review-cli-setup-navigation-v1.json`, `CHANGELOG.md`. No overlapping
uncommitted edits existed at contract creation.

## References and limits

Reuse the [versioned synthesis](chatgpt-claude-reference.zh-CN.md), without
executing target apps or rereading research originals. ChatGPT M03/M07,
R-G-STORE and R-G-RUN motivate explicit durable versus temporary state and
configuration identity. Claude M03/M07, R-C-RESTORE and S-C-CONFIG motivate
explicit activation and accurate recovery. Adapt these principles to the
already selected local file. Neither line proves terminal navigation or
PocketChat's setup behavior; local regressions carry that evidence.
Direct and indirect Apple Notes access remains prohibited.

## Completion check and implementation plan

1. Add discriminating tests for option 3 with present/absent targets, and for
   declined-save draft recovery in first-profile, add and edit flows. Observe
   their failures before implementation. Assert no network and no early writes.
2. Route option 3 to the existing manager or an actionable missing-target
   explanation. Reuse the current draft seed for both Back and declined Save,
   including any startup-default choice already reviewed.
3. Add a real PTY journey: choose existing settings, return to adding, decline
   Save, correct the draft, explicitly save, return without applying, reopen
   and inspect the saved configuration. Verify zero provider requests, exact
   file content and retained history. Cover cancellation after declined Save.
4. Run affected setup/config/activation/model/agent/PTY regressions and CI's
   E9/F lint once. Verify documentation links/whitespace and obtain one
   independent fresh-context review, then checkpoint with the published identity.

Failure handling stays in the current revision-bound config writer. Read-only
manager navigation creates no session, trace or office workspace. Closing the
process discards unsaved drafts; saved configuration is available on restart.
No background work needs cancellation or recovery.

Budget: one bounded maintenance cycle and up to three review rounds. Reuse prior
unaffected evidence; full-suite/browser/build checks are not required for this
terminal navigation change. Record unexecuted checks as not run. Rollback: a
normal revert of this patch; no user data is removed or downgraded.

## Evidence

C / verified static reading: the service validator only accepts 1/2 despite
advertising 3; declining Save leaves the draft loop and loses entered fields.
V / not run at contract creation: all new navigation and recovery checks.
Actual commands/results and independent review will be recorded in the
[review record](review-cli-setup-navigation-v1.json).

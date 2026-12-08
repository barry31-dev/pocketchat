# Windows overwrite lock retry

**Goal:** Keep allowlisted file overwrites reliable when Windows briefly denies replacement of a destination held by a concurrent writer.

**Not doing:** No broader retry policy, permission changes, destination deletion, alternate destination, or changes to create-only writes and workspace boundaries.

**Done when:** A regression fails before the fix and passes after it; Windows access/sharing failures retry within a short fixed bound; persistent and unrelated errors still fail and clean only the owned staging file; existing overwrite and concurrency checks pass.

**Evidence:** Exact-candidate GitHub Actions for this slice, focused tests and lint, recorded in the review record.

**Write scope:** pocketchat/tools.py, tests/test_tools.py, and this slice contract; the candidate review record documents the exact diff.

**Budget / stop:** One red-green implementation and one fresh-context diff review. Stop if the Windows failure has a different cause or the bounded retry weakens an existing refusal or cleanup guarantee.

**Rollback / next:** Ordinary revert of this isolated retry and regression. Continue the existing PR only after exact-candidate checks pass.

**References and limits:** The existing ChatGPT/Claude synthesis M03/M04 informs explicit failure and recovery evidence; R-G-STORE/R-G-FLOW and R-C-RESTORE/R-C-FLOW describe their studied systems and do not establish Windows filesystem behavior. The observed Windows CI failure and local regression own this decision; no target-product behavior is inferred.

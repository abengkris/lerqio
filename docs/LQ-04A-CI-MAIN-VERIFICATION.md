# LQ-04A CI Main Verification & Baseline Freeze

Verification timestamp: `2026-12-29T14:02:22Z`

Repository: <https://github.com/abengkris/lerqio>

## Official Main Baseline

- Default branch: `main`
- Official `main` HEAD: `2cd381e066aa36282dd726283e719dd8253f6966`
- Main CI run: [52527180981](https://github.com/abengkris/lerqio/actions/runs/52527180981)
- Main CI tested SHA: `2cd381e066aa36282dd726283e719dd8253f6966`
- Main CI final status: `completed` / `success`
- Jobs: 8 passed, 0 failed, 0 skipped, 0 cancelled

## Pull Request History

| PR | Scope | Status | Merge commit |
| --- | --- | --- | --- |
| #1 | Brand Identity | Merged | `7468e767a6dbb07478aea10d0371546e04368852` |
| #2 | LQ-01 Autosave Concurrency & Data Integrity | Merged | `cff1fa9c5a75279446492e79f9b235793ab9d434` |
| #3 | LQ-02 Notes Autosave/Recovery & Path Containment | Merged | `9432297fdb8c4defc8ef86e074c48e93d29f5274` |
| #4 | LQ-03 Filesystem Security & TOCTOU Hardening | Merged | `559e469dac2d70fbcd2196c6286d71daf87e7b22` |
| #5 | LQ-04 CI & Quality Gates | Merged | `2cd381e066aa36282dd726283e719dd8253f6966` |

## Main CI Verification

Run `52527180981` ran on a `push` event for `main` at the official baseline SHA.

All eight jobs completed successfully:

1. `JavaScript syntax`
2. `Filesystem security (Linux)`
3. `Browser tests (Linux)`
4. `Python unit tests (ubuntu-24.04, 3.9)`
5. `Python unit tests (ubuntu-24.04, 3.14)`
6. `Python unit tests (macos-15, 3.14)`
7. `Python unit tests (windows-latest, 3.9)`
8. `Python unit tests (windows-latest, 3.14)`

Verified job evidence:

- `Filesystem security (Linux)` ran `tests.test_app.ProjectStorageTests`
  (12 tests, `OK`) and `tests.test_filesystem_security` (22 tests, `OK`).
- `Browser tests (Linux)` ran the full suite with
  `LERQIO_REQUIRE_BROWSER_TESTS=1`: 128 tests passed in 32.549s, ending in
  `OK`; both `NotesBrowserTests` and `AutosaveBrowserTests` executed; the skip
  guard reported `browser test classes executed with no skips`.
- The macOS job waited for runner capacity and then completed successfully;
  the final run required no code or workflow changes.

## Local Regression Verification

Verified on `main` at `2cd381e066aa36282dd726283e719dd8253f6966`:

- `LERQIO_REQUIRE_BROWSER_TESTS=1 python3 -m unittest discover tests`:
  **128 tests passed**, no skips.
- `python3 -m unittest -v tests.test_filesystem_security`:
  **22 tests passed**.
- `LERQIO_REQUIRE_BROWSER_TESTS=1 python3 -m unittest -v tests.test_notes tests.test_autosave`:
  **15 browser tests passed**.
- `python3 -m py_compile app.py projects.py fountain.py fdx.py`: passed.
- `node --check web/app.js`: passed.
- `node --check web/sw.js`: passed.
- `git diff --check`: passed.

### LQ-01 regression coverage

Executed by the browser suite, including:

- `test_rapid_save_triggers_serialize_and_coalesce`
- `test_rapid_triggers_with_newer_edits_persist_latest_revision`
- `test_typing_during_save_keeps_newer_edit_and_draft_dirty`
- `test_visibility_hidden_and_blur_during_pending_save_do_not_overlap`
- `test_failed_save_retains_draft_and_retry_persists_latest`
- `test_localstorage_recovery_after_interrupted_save`

### LQ-02 regression coverage

Executed by the browser suite, including:

- `test_rapid_save_triggers_coalesce_latest_text`
- `test_typing_during_save_keeps_newer_text_and_draft`
- `test_visibility_and_blur_during_pending_save_do_not_overlap`
- `test_failed_save_keeps_draft_and_retry_persists_latest`
- `test_empty_note_draft_recovers_after_interrupted_save`
- `test_switching_notes_flushes_save_and_isolates_files`
- `test_switching_projects_flushes_pending_save`
- `test_malformed_draft_is_discarded`
- `test_inaccessible_local_storage_does_not_break_saves`

### LQ-03 security regression coverage

`tests/test_filesystem_security.py` passed 22 tests covering:

- symlinked workspace, project, metadata, screenplay, history directory,
  snapshot, notes, and trash rejection
- path traversal rejection for slugs, note categories, note names, and
  snapshot ids
- metadata/screenplay/history/notes containment and unexpected file types
  (directories, FIFOs, sockets)
- delete/trash behavior, including symlinks inside moved projects and
  symlinked trash rejection
- descriptor-relative write isolation during category-directory and
  project-directory swaps on platforms with `dir_fd` support
- collision-suffixed history snapshot listing and reading

Portable fallback smoke check: running the security module with
`projects._HAS_DIR_FD = False` passed 20 tests; the 2 descriptor-relative
swap tests were skipped because that primitive is unavailable. The fallback
validates with `lstat`, exclusive temp files, and `os.replace`, with the
documented directory-component swap TOCTOU limitation.

## Branch Protection Verification

Read back from `GET /repos/abengkris/lerqio/branches/main/protection`:

| Policy | Verified value |
| --- | --- |
| Required status checks | Exactly 8 CI check names |
| Strict status checks | Enabled |
| Enforce admins | Enabled |
| Pull request required | Enabled |
| Minimum approvals | 0 |
| Conversation resolution | Required |
| Force pushes | Disabled |
| Branch deletion | Disabled |
| Signed commits | Not required |
| Linear history | Not required |
| Repository rulesets | 0 |

Required checks exactly match the eight workflow job names listed above.

## Workflow Activation

- `.github/workflows/ci.yml` is present on `main`.
- GitHub Actions workflow `CI` is `active`.
- The `push` workflow for the merged baseline run completed successfully:
  <https://github.com/abengkris/lerqio/actions/runs/52527180981>

## Residual Risks

- `macos-15` hosted-runner capacity can delay or postpone the macOS job; the
  rerun completed, but future runs may still wait in queue.
- Portable platforms without `dir_fd` support retain the documented
  directory-component swap TOCTOU limitation; the workspace must not be
  writable by untrusted local users when that protection is required.
- Parent directories above the canonical workspace root are trusted.
- Concurrent browser tabs remain last-write-wins.
- Writes are atomic but not `fsync`ed.
- A local attacker with workspace write access can still remove or replace
  workspace entries; the guarantee is that Lerqio never reads, writes, or
  deletes outside the workspace.
- Branch protection does not require peer review approval (0 approvals) so
  the repository owner can still merge with CI checks and conversation
  resolution enforced.

## Baseline Declaration

**Lerqio LQ-04 Baseline — VERIFIED**

This baseline declares that:

- Brand Identity is integrated.
- LQ-01 Autosave Concurrency & Data Integrity is integrated.
- LQ-02 Notes Autosave/Recovery & Path Containment is integrated.
- LQ-03 Filesystem Security & TOCTOU Hardening is integrated.
- LQ-04 CI & Quality Gates is integrated.
- Main branch CI is verified.
- Quality gates are verified.
- Regression suite passed.

## Post-Merge Verification — PR #6

- Verification date: `2026-12-29` (GitHub metadata: PR #6 merged at
  `2026-12-29T15:07:57Z`; main CI run `52548726389` completed at
  `2026-12-29T15:09:14Z`)
- PR #6: [abengkris/lerqio#6](https://github.com/abengkris/lerqio/pull/6)
- PR #6 status: `MERGED` (`closed`, `merged=true`)
- Merge commit SHA: `cca3507af569f09431beb940e940883c6d2e9e61`
- Post-merge `main` HEAD: `cca3507af569f09431beb940e940883c6d2e9e61`
- Main CI run: [52548726389](https://github.com/abengkris/lerqio/actions/runs/52548726389)
- Main CI tested SHA: `cca3507af569f09431beb940e940883c6d2e9e61`
- Main CI result: `completed` / `success` — 8/8 checks successful, 0 failed,
  0 skipped, 0 cancelled

The original LQ-04A baseline SHA in the sections above remains
`2cd381e066aa36282dd726283e719dd8253f6966` with CI run `52527180981`
(8/8 successful). That historical baseline is unchanged because it records the
exact commit verified during the initial LQ-04A verification. The post-merge
repository state is `main` at
`cca3507af569f09431beb940e940883c6d2e9e61`, which adds the LQ-04A verification
documentation merged via PR #6 and is verified by main CI run `52548726389`
(8/8 successful).

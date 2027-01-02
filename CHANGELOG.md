# Changelog

## Unreleased

- LQ-08 inline tokenizer and HTML/FDX parity: `inline_runs()` is the canonical
  inline tokenizer with `visible_text()` and the `inline()` HTML adapter; HTML
  and FDX render from the same runs, including title pages. Pagination measures
  visible text and dialogue splits preserve style runs; `analyse()` reads scene
  headings and character cues as visible text. See
  `docs/fountain-support.md` and `docs/export.md`.
- LQ-04A: verify the merged LQ-04 baseline on `main` (`2cd381e`), including
  the successful 8-job main CI run, the 128-test suite with mandatory browser
  tests, Python/JavaScript checks, LQ-03 filesystem security regression
  coverage, and branch protection required checks. Detailed verification is
  recorded in `docs/LQ-04A-CI-MAIN-VERIFICATION.md`.
- Filesystem security: anchor workspace operations to directory descriptors
  with `O_NOFOLLOW`/`O_DIRECTORY`, reject symlinked workspace, project,
  metadata, screenplay, history, notes, and trash entries, validate regular
  file types, and move deleted projects without following symlinks. Platforms
  without `dir_fd` support retain lstat validation with documented TOCTOU
  limitations.
- CI: add GitHub Actions workflow for pull requests to `main`, pushes to
  `main`, and manual dispatch. It runs JavaScript syntax checks, Python 3.9 and
  3.14 unit/compile checks on Ubuntu and Windows, Python 3.14 on macOS, Linux
  filesystem security tests, and the full Playwright/Chromium browser suite
  with mandatory browser execution; failed browser tests upload logs,
  screenshots, and Playwright traces.
- History: accept collision-suffixed snapshot IDs so rapid saves stay visible
  and capped at the intended limit.
- Tests: resolve temporary workspaces so path checks match runtime behavior on
  macOS and Windows, and keep failed-save routes through reload in browser
  recovery tests so they do not race the pagehide flush.
- Notes autosave: serialize writes with revision tracking, recover unsaved
  drafts from versioned localStorage entries, flush before note/project
  switches, and reject symlinked note paths.
- Autosave: serialize screenplay saves, coalesce triggers, and keep newer
  edits and localStorage drafts dirty until the latest revision is persisted.
- Official brand identity: geometric Scene Mark (screenplay page + play
  triangle), outlined Instrument Serif wordmark, horizontal/stacked/symbol
  lockups, monochrome and reversed variants, favicon/ICO, PWA and Apple touch
  icons, social previews, and `BRAND_GUIDELINES.md`.
- Browser favicon, Apple touch icon, PWA manifest icons, and metadata now use
  the new brand assets. `CACHE` remains `v1`.
- Notes: per-project `bible`, `characters`, `world`, and `research` notes stored
  as plain Markdown under `notes/<category>/`, edited in a Notes dialog with
  autosave.
- Outline panel: Section Headings and Synopses extracted by the parser and
  shown next to Scenes.
- Rename and delete projects from the project panel. Delete moves the folder to
  `<workspace>/trash/`; rename keeps the folder slug.
- History is reachable from the mobile topbar again.
- Service worker is skipped on loopback so development never serves stale
  assets; `CACHE` stays at `v1` until the beta release.

## 0.1.0

Initial release.

- Fountain parser ported from the `nyousefi/Fountain` reference parser.
- Pagination using the reference layout rules, with `(MORE)` / `(CONT'D)`
  dialogue splits.
- Live HTML preview with screenplay CSS.
- Scene navigator, page/minute estimate, character and location counts,
  structural checks.
- Local projects in `~/.lerqio` (`--workspace` override), autosave, and
  snapshot history (last 50).
- Export to standalone HTML, Final Draft `.fdx`, and `.fountain`.
- Responsive UI with mobile tabs and PWA app-shell caching.
- Optional LAN access with a token gate (`--host 0.0.0.0`).

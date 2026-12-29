# AGENTS.md

Guidance for coding agents working on lerqio.

## What this is

lerqio is a local-first screenplay editor for Fountain files. It is a Python
stdlib HTTP server (`app.py`) plus a vanilla HTML/CSS/JS UI (`web/`). No
third-party dependencies, no build step, no database. Brand source assets live
in `assets/brand/`; the runtime icons in `web/` are generated copies.

## Architecture rules

- **`fountain.py` is the only parser.** Do not re-implement Fountain parsing in
  JavaScript. The browser gets parsed HTML and stats from the server.
- **`app.py` is HTTP only.** Routing, JSON encoding, static files, token gate.
  No parsing or disk access.
- **`projects.py` owns disk access.** Every read/write of the workspace goes
  through it. Validate project slugs, snapshot ids, note categories, and note
  names there.
- **`fdx.py` exports from the parsed `Script`.** No re-parsing.
- Keep `Element` / `Script` in `fountain.py` as the shared data model.
- Code, comments, docs, UI text, and commit messages are in **English**.
- Python 3.9+ compatible (no `match`, no `X | Y` type syntax at runtime, use
  `from __future__ import annotations`).

## Commands

```bash
python3 app.py                                  # local, ~/.lerqio
python3 app.py --workspace /path/to/workspace   # override workspace
python3 app.py --host 0.0.0.0                   # LAN + token
python3 -m unittest discover tests              # full test suite
python3 assets/brand/build/generate-assets.py   # regenerate brand assets (optional)
```

## Security boundaries

- Default bind is `127.0.0.1`. Never default to `0.0.0.0`.
- With `--host` on a non-loopback address, a random token is required for
  every non-loopback request (cookie or `Authorization: Bearer`). Keep the
  `_authorised` check.
- Project slugs are validated (`^[a-z0-9][a-z0-9-]{0,63}$`) and storage
  operations stay under the workspace through anchored directory descriptors.
  `trash` is a reserved slug.
- `projects.py` performs workspace I/O through `_Dir` directory handles with
  `dir_fd` + `O_NOFOLLOW`/`O_DIRECTORY` on POSIX. Do not replace these with
  resolve-then-open path checks. Reject symlinks and non-regular file types at
  the operation boundary; keep the portable lstat fallback documented.
- Deleting a project moves its folder to `<workspace>/trash/`; never
  `rmtree` a project directory from request handling.
- Snapshot ids are validated before reading files.
- Note categories are limited to `bible`, `characters`, `world`, `research`;
  note names use the slug pattern and note I/O stays inside
  `notes/<category>/`.
- Request bodies are capped (`MAX_BODY_BYTES`, `MAX_SCRIPT_BYTES`,
  `MAX_NOTE_BYTES`).
- Static files are served only from `web/`; no path traversal.
- HTML output is escaped; inline styling is converted after escaping.

## Frontend rules

- The service worker is not registered on loopback; bump `CACHE` in
  `web/sw.js` only when cutting a release, not per change.
- Edit brand artwork in `assets/brand/build/generate-assets.py`, never the
  generated SVG/PNG copies in `web/`. Run the generator after brand changes.
  Read `BRAND_GUIDELINES.md` before changing colors, geometry, or usage.
- Mobile-specific show/hide rules in `web/style.css` target the
  `sec-outline`, `sec-scenes`, `sec-stats`, `sec-checks` classes, not
  `:nth-child`, so adding a panel does not shift them.

## Tests

- Changing `fountain.py` requires updating/running `tests/test_fountain.py`.
  Fixtures in `tests/fixtures/` come from the MIT-licensed reference
  implementation and must stay in sync with the ported rules.
- Changing `fdx.py` requires `tests/test_fdx.py` (XML well-formedness).
- Changing `app.py` or `projects.py` requires `tests/test_app.py`.
- Filesystem boundary and TOCTOU tests live in
  `tests/test_filesystem_security.py`; keep symlink, traversal, unexpected
  file-type, trash, and directory-swap coverage when changing `projects.py`.
- Notes autosave/recovery browser tests live in `tests/test_notes.py` and
  `tests/test_autosave.py` and use Playwright + Chromium; set
  `LERQIO_REQUIRE_BROWSER_TESTS=1` to fail instead of skipping.
- Run `python3 -m unittest discover tests` before finishing. Also run
  `python3 -m py_compile app.py projects.py fountain.py fdx.py` and
  `node --check web/app.js` / `node --check web/sw.js` when touching those
  files.

## CI

- `.github/workflows/ci.yml` is the quality gate for pull requests to `main`,
  pushes to `main`, and manual dispatch. Keep all jobs required for merges and
  keep browser tests mandatory with `LERQIO_REQUIRE_BROWSER_TESTS=1`; a green
  run must mean they actually ran. Do not treat skipped browser tests as
  success.
- The Ubuntu 24.04 browser job installs pinned Playwright and Chromium, runs
  `LERQIO_REQUIRE_BROWSER_TESTS=1 python3 -m unittest discover tests`, and
  uploads `artifacts/` (test log, screenshots, Playwright traces) on failure.
  Set `LERQIO_BROWSER_ARTIFACTS` locally to exercise artifact capture.
- The Python matrix covers the minimum and current supported Python versions
  on Ubuntu and Windows, plus current Python on macOS for POSIX filesystem
  compatibility. The dedicated Linux filesystem security job
  runs current storage security tests plus `tests/test_filesystem_security.py`
  when that module is present.
- Pin GitHub Actions to immutable commit SHAs, keep workflow permissions at
  `contents: read`, avoid secrets, and do not add runtime dependencies. When
  adding JavaScript or test modules, update workflow coverage at the same time.
- CI-only Python tooling is pinned in `.github/requirements-ci.txt`; the app
  and non-browser tests stay stdlib only.
## Do not add without being asked

- Offline editing/sync (service worker caches the shell only).
- Cloud, accounts, collaboration, AI features.
- WYSIWYG editing or a client-side parser.
- New dependencies (stdlib is a hard constraint for the core). Optional brand
  regeneration tooling (`fonttools`, `pillow`, `rsvg-convert`) is used only by
  `assets/brand/build/generate-assets.py` and is never imported by the app.
- Import of `.fdx` (export only).

## Attribution

Parser, paginator, fixtures, and preview CSS derive from
[nyousefi/Fountain](https://github.com/nyousefi/Fountain) (MIT, Nima Yousefi &
John August). FDX layout follows screenplain (MIT, Martin Vilcans). Keep
`ATTRIBUTION.md`, the headers in `fountain.py` / `fdx.py`, and `LICENSE`
intact when editing.

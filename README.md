# lerqio

[![CI](https://github.com/abengkris/lerqio/actions/workflows/ci.yml/badge.svg)](https://github.com/abengkris/lerqio/actions/workflows/ci.yml)

A local-first screenplay editor for the [Fountain](https://fountain.io) format.
Write in plain text, preview formatted pages live, check your structure, and
export to HTML, Final Draft (`.fdx`), or `.fountain`. No accounts, no cloud,
no dependencies beyond Python 3.9+.

```
lerqio/
  app.py            HTTP server, JSON API, token gate for LAN access
  fountain.py       Fountain parser, paginator, HTML renderer, checks
  fdx.py            Final Draft XML export
  projects.py       Workspace, projects, notes, history snapshots
  web/              Browser UI (vanilla HTML/CSS/JS, installable PWA)
  assets/brand/     Logo, icon, and social assets + regeneration script
  tests/            unittest suite; browser autosave/Notes tests need Playwright
  docs/             Format support and export notes
```

## Run

```bash
python3 app.py                       # http://127.0.0.1:8000, workspace ~/.lerqio
python3 app.py --workspace ~/films   # store projects elsewhere
python3 app.py --host 0.0.0.0        # expose on the LAN with a token
```

With `--host 0.0.0.0` the server prints a LAN URL containing a random access
token. Open that URL once on each device to set the cookie. Non-loopback
requests without the token are rejected.

## Using it

1. **New** — create a project (title and author become the Fountain title page).
2. **Write** — edit `script.fountain` in the editor; the preview updates live.
3. **Outline** — sections (`# Act One`) and synopses (`= ...`) are listed in the
   Outline panel; click one to jump to its line.
4. **Scenes / Info** — jump to scene headings, read page and minute estimates,
   character and location counts, and structural checks.
5. **Notes** — keep a bible, character, world, and research notes per project.
   Notes are plain text files under `notes/`, autosaved like the script with
   recoverable local drafts if a save is interrupted.
6. **Rename / Delete** — use the buttons under the project list. Renaming
   changes the display title only (the folder slug stays put). Deleting moves
   the whole project folder to `<workspace>/trash/<slug>-<timestamp>/`; it
   disappears from lerqio but the files can be recovered by hand.
7. **Save** — autosaves while you type; **Save** (Ctrl/Cmd+S) creates a history
   snapshot. Restore any snapshot from **History**.
8. **Export** — print-ready HTML, Final Draft `.fdx`, or the raw `.fountain`.

On phones and tablets the same UI reflows to a single column with bottom tabs
(Write / Preview / Scenes / Info). On desktop, preview sits next to the editor.

## Workspace layout

```
~/.lerqio/
  my-film/
    project.json       title, author, draft date, contact, target minutes
    script.fountain    the screenplay
    history/           timestamped snapshots (newest 50 kept)
    notes/
      bible/overview.md
      characters/overview.md
      world/overview.md
      research/overview.md
```

Notes are free-form Markdown files. The four category folders are fixed; any
additional `.md` file you drop in a folder shows up in the Notes dialog.
Missing files read as empty and are created on first save.

Workspace operations use descriptor-relative I/O with `O_NOFOLLOW` and
`O_DIRECTORY` on POSIX (Linux, macOS, BSDs) so symlink swaps inside the
workspace cannot escape project directories. Platforms without `dir_fd`
support (notably Windows) fall back to `lstat` validation and atomic replace;
on those platforms do not make the workspace writable by untrusted local
users. See `DESIGN.md` for the threat model and guarantees.

## Brand

The official logo, icon set, and social images live in `assets/brand/`.
[`BRAND_GUIDELINES.md`](BRAND_GUIDELINES.md) covers usage, clear space, color,
and typography. The running app has no build step: browser icons and manifest
icons are served from `web/` and kept in sync by
`python3 assets/brand/build/generate-assets.py` (regeneration only; the app
itself stays Python stdlib only).

## Tests

The application and non-browser tests are Python 3.9+ and need no third-party
packages. Browser tests use Playwright and Chromium; the CI-only Playwright
pin lives in `.github/requirements-ci.txt`.

Run the suite locally (browser test classes skip if Playwright or Chromium is
unavailable):

```bash
python3 -m unittest discover tests
```

Run the complete local quality gate, which requires the browser tests:

```bash
python3 -m py_compile app.py projects.py fountain.py fdx.py
node --check web/app.js
node --check web/sw.js
LERQIO_REQUIRE_BROWSER_TESTS=1 python3 -m unittest discover tests
```

To install the browser test dependencies locally:

```bash
python3 -m pip install -r .github/requirements-ci.txt
python3 -m playwright install --with-deps chromium
```

247 tests cover the parser (against the reference implementation's fixtures),
pagination, HTML rendering, FDX export, outline extraction, note storage and
path safety, filesystem boundary/TOCTOU hardening, Notes autosave/recovery and
screenplay autosave/storage reliability in a real browser, project storage, the
HTTP API, the LAN token gate, and served brand assets.
`LERQIO_REQUIRE_BROWSER_TESTS=1` makes missing Playwright or Chromium fail
instead of skipping; `LERQIO_CHROMIUM=/path/to/chrome` selects a browser binary
explicitly.

## Continuous integration

`.github/workflows/ci.yml` runs on pull requests targeting `main`, pushes to
`main`, and manual workflow dispatch. The workflow has four job groups:

- **JavaScript syntax** — Node.js 24 validates `web/app.js` and `web/sw.js`.
- **Python unit tests** — Python 3.9 and 3.14 on Ubuntu 24.04 and Windows,
  plus Python 3.14 on macOS for POSIX filesystem compatibility, run
  `py_compile` plus the non-browser test suite. The filesystem security module
  is included automatically when present.
- **Filesystem security** — Linux runs the storage/symlink security tests and
  the full filesystem security regression module when present.
- **Browser tests** — Ubuntu 24.04 with Python 3.14, Playwright 1.66.1, Chromium, and
  required system dependencies runs the full suite with
  `LERQIO_REQUIRE_BROWSER_TESTS=1`; missing browser support fails the job.
  Logs, screenshots, and Playwright traces from failed browser tests upload as
  workflow artifacts.

Browser tests and artifact capture run on Linux. The macOS and Windows jobs
cover non-browser filesystem and API behavior; passing CI on a platform is
evidence for the tests that ran, not a claim of full browser or security parity
across every platform.

## Docs

- [`docs/fountain-support.md`](docs/fountain-support.md) — syntax supported, inline tokenizer, pagination and analysis
- [`docs/export.md`](docs/export.md) — HTML/FDX rendering and export formats
- [`DESIGN.md`](DESIGN.md) — product and UI design decisions
- [`BRAND_GUIDELINES.md`](BRAND_GUIDELINES.md) — logo, color, icon, and usage
  rules
- [`AGENTS.md`](AGENTS.md) — contributor/agent guidelines

## License

MIT — see [`LICENSE`](LICENSE). Parser, paginator and fixtures derive from
[nyousefi/Fountain](https://github.com/nyousefi/Fountain) (MIT); see
[`ATTRIBUTION.md`](ATTRIBUTION.md).

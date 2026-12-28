# Contributing to lerqio

Thanks for helping. Keep it small and stdlib-only.

## Setup

No installation needed. Run the app and tests with Python 3.9+:

```bash
python3 app.py
python3 -m unittest discover tests
```

## Ground rules

- Python stdlib only for the core. No new dependencies without discussion.
- No build step for the web UI (vanilla HTML/CSS/JS).
- English for code, comments, docs, and UI text.
- `fountain.py` is the only parser; `projects.py` is the only module that
  touches the workspace on disk.
- Read [`AGENTS.md`](AGENTS.md) for architecture and security constraints.

## Tests

Every behaviour change needs a test:

- Parser/pagination/rendering → `tests/test_fountain.py`
- FDX export → `tests/test_fdx.py`
- Storage/API/auth → `tests/test_app.py`

Fixtures in `tests/fixtures/` are copied from the MIT-licensed reference
implementation and must not be edited to make a test pass; fix the parser.

## Pull requests

- One concern per PR; describe what changed and why.
- Run the full suite and report the result.
- Do not remove attribution or license notices.

## Reporting bugs

Include the Fountain snippet that reproduces the issue, the expected element
type or page count, and what lerqio produced.

"""Optional Playwright failure artifacts for browser regression tests.

When ``LERQIO_BROWSER_ARTIFACTS`` names a directory, browser pages are traced
and failed tests save a full-page screenshot and a Playwright trace zip there.
Nothing is written unless that directory is configured and a test fails.
"""

import os
from pathlib import Path


def _output_dir():
    value = os.environ.get("LERQIO_BROWSER_ARTIFACTS", "").strip()
    return Path(value) if value else None


def start(page):
    root = _output_dir()
    if root is None:
        return False
    root.mkdir(parents=True, exist_ok=True)
    page.context.tracing.start(screenshots=True, snapshots=True, sources=False)
    return True


def _failed(test):
    outcome = getattr(test, "_outcome", None)
    result = getattr(outcome, "result", None)
    if result is None:
        return False
    failures = list(getattr(result, "failures", []))
    failures.extend(getattr(result, "errors", []))
    for case, _ in failures:
        if case is test or getattr(case, "test_case", None) is test:
            return True
    return False


def stop(test, page, started):
    if not started:
        return
    root = _output_dir()
    if root is not None and _failed(test):
        name = test.id().replace(".", "_")
        try:
            page.screenshot(
                path=str(root / (name + ".png")), full_page=True)
        except Exception:
            pass
        try:
            page.context.tracing.stop(path=str(root / (name + ".zip")))
            return
        except Exception:
            pass
    try:
        page.context.tracing.stop()
    except Exception:
        pass

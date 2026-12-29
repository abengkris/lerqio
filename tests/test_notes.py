"""Browser regression tests for Notes autosave and draft recovery.

The tests drive the real UI and HTTP server with Playwright. They are skipped
when Playwright or Chromium is unavailable unless
``LERQIO_REQUIRE_BROWSER_TESTS=1``, which turns those skips into failures for
CI environments that are expected to run browser tests.
"""

import json
import os
import queue
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover - optional test dependency
    sync_playwright = None

try:
    from tests import browser_artifacts
except ImportError:  # when tests are imported as top-level modules
    import browser_artifacts

import app
import projects

NOTE_SAVE_ROUTE = "**/api/projects/*/notes/*/*"
REQUIRE_BROWSER = os.environ.get("LERQIO_REQUIRE_BROWSER_TESTS") == "1"


def launch_chromium(playwright):
    override = os.environ.get("LERQIO_CHROMIUM")
    if override:
        return playwright.chromium.launch(executable_path=override)
    candidates = sorted(
        Path.home().glob(".cache/ms-playwright/chromium-*/chrome-linux*/chrome"),
        reverse=True,
    )
    if candidates:
        return playwright.chromium.launch(executable_path=str(candidates[0]))
    return playwright.chromium.launch()


class NotesBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if sync_playwright is None:
            message = "playwright is not installed"
            if REQUIRE_BROWSER:
                raise AssertionError(message)
            raise unittest.SkipTest(message)
        cls._playwright = sync_playwright().start()
        try:
            cls.browser = launch_chromium(cls._playwright)
        except Exception as exc:  # pragma: no cover - environment dependent
            cls._playwright.stop()
            message = "Chromium is not available: %s" % exc
            if REQUIRE_BROWSER:
                raise AssertionError(message)
            raise unittest.SkipTest(message)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls._playwright.stop()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.workspace = Path(self.tmp.name)
        self.other = projects.create_project(self.workspace, "Other Project", "QA")
        self.project = projects.create_project(self.workspace, "Notes Test", "Jane")
        self.slug = self.project["slug"]
        self.initial = self.project["script"]
        projects.save_note(self.workspace, self.slug, "bible", "overview",
                           "Bible start.\n")
        projects.save_note(self.workspace, self.slug, "characters", "maya",
                           "Maya start.\n")
        projects.save_note(self.workspace, self.slug, "world", "gotham",
                           "Gotham start.\n")

        # Keep this project newer than the other project so the UI opens it.
        old = time.time() - 60
        other_script = self.workspace / self.other["slug"] / projects.SCRIPT_FILE
        os.utime(other_script, (old, old))

        self.server = app.make_server(self.workspace, "127.0.0.1", 0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:%d" % self.port
        self.page = self.browser.new_page()
        self._trace_started = browser_artifacts.start(self.page)
        self.requests = []
        self.page.goto(self.base)
        self._wait_loaded(self.initial)

    def tearDown(self):
        browser_artifacts.stop(self, self.page, self._trace_started)
        self.page.close()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.tmp.cleanup()

    # -- helpers ----------------------------------------------------------

    def _wait_loaded(self, expected):
        self.page.wait_for_selector("#editor")
        self.page.wait_for_function(
            "(expected) => document.querySelector('#project-title').value === "
            "'Notes Test' && document.querySelector('#editor').value === expected",
            arg=expected,
        )

    def _key(self, category="bible", entry="overview"):
        return "lerqio:note-draft:%s:%s:%s" % (self.slug, category, entry)

    def _draft(self, category="bible", entry="overview"):
        raw = self.page.evaluate(
            "(key) => localStorage.getItem(key)", self._key(category, entry)
        )
        if raw is None:
            return None
        data = json.loads(raw)
        if not isinstance(data, dict) or data.get("v") != 1:
            self.fail("unexpected note draft payload: %r" % raw)
        return data.get("text")

    def _set_draft(self, text, category="bible", entry="overview"):
        payload = json.dumps({"v": 1, "text": text})
        self.page.evaluate(
            "(args) => localStorage.setItem(args.key, args.payload)",
            {"key": self._key(category, entry), "payload": payload},
        )

    def _open_notes(self, expected):
        self.page.click("#notes-btn")
        self.page.wait_for_selector("#notes-dialog[open]")
        self._wait_note(expected)

    def _wait_note(self, expected):
        self.page.wait_for_function(
            "(expected) => { const el = document.querySelector('#note-text'); "
            "return el && !el.disabled && el.value === expected; }",
            arg=expected,
        )

    def _select_note(self, label, expected):
        self.page.locator("#notes-list button", has_text=label).click()
        self._wait_note(expected)

    def _set_note(self, text):
        self.page.fill("#note-text", text)

    def _wait_status(self, text):
        self.page.wait_for_function(
            "(expected) => document.querySelector('#note-status').textContent "
            "=== expected",
            arg=text,
        )

    def _server_note(self, category, entry):
        url = "%s/api/projects/%s/notes/%s/%s" % (
            self.base, self.slug, category, entry)
        with urllib.request.urlopen(url, timeout=5) as response:
            return json.loads(response.read().decode("utf-8"))["text"]

    def _hold_note_puts(self):
        held = queue.Queue()

        def handler(route):
            if route.request.method != "PUT":
                route.continue_()
                return
            self.requests.append(json.loads(route.request.post_data or "{}"))
            held.put(route)

        self.page.route(NOTE_SAVE_ROUTE, handler)
        return held

    def _next_request(self, held, timeout=5):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                route = held.get_nowait()
                return route, json.loads(route.request.post_data or "{}")
            except queue.Empty:
                self.page.wait_for_timeout(25)
        self.fail("timed out waiting for a note save request")

    def _assert_no_pending_request(self, held, wait_ms=300):
        self.page.wait_for_timeout(wait_ms)
        self.assertTrue(held.empty(), "note save requests overlapped")

    # -- regression tests -------------------------------------------------

    def test_typing_during_save_keeps_newer_text_and_draft(self):
        held = self._hold_note_puts()
        first = "Bible first edit.\n"
        second = "Bible second edit.\n"
        self._set_draft("Other note draft", "characters", "maya")

        self._open_notes("Bible start.\n")
        self._set_note(first)
        self.page.keyboard.press("Control+s")
        route1, body1 = self._next_request(held)
        self.assertEqual(body1["text"], first)

        self._set_note(second)
        self.assertEqual(self._draft(), second)
        self._wait_status("Unsaved…")
        self._assert_no_pending_request(held, 1000)

        route1.continue_()
        route2, body2 = self._next_request(held)
        self.assertEqual(body2["text"], second)
        self.assertEqual(self._draft(), second)
        self._wait_status("Unsaved…")
        self.assertEqual(self.page.input_value("#note-text"), second)
        self.assertEqual(self._server_note("bible", "overview"), first)

        route2.continue_()
        self._wait_status("Saved")
        self.page.wait_for_function(
            "(key) => localStorage.getItem(key) === null", arg=self._key()
        )
        self.assertEqual(self._server_note("bible", "overview"), second)
        self.assertEqual(self._draft("characters", "maya"), "Other note draft")

    def test_visibility_and_blur_during_pending_save_do_not_overlap(self):
        held = self._hold_note_puts()
        first = "Pending first.\n"
        second = "Pending second.\n"

        self._open_notes("Bible start.\n")
        self._set_note(first)
        self.page.keyboard.press("Control+s")
        route1, _ = self._next_request(held)

        self._set_note(second)
        self.page.evaluate("document.querySelector('#note-text').blur()")
        self.page.evaluate(
            """() => {
              Object.defineProperty(document, 'visibilityState', {
                configurable: true,
                get: () => 'hidden',
              });
              document.dispatchEvent(new Event('visibilitychange'));
            }"""
        )
        self._assert_no_pending_request(held, 500)

        route1.continue_()
        route2, body2 = self._next_request(held)
        self.assertEqual(body2["text"], second)
        route2.continue_()
        self._wait_status("Saved")
        self.assertEqual(self._server_note("bible", "overview"), second)

    def test_rapid_save_triggers_coalesce_latest_text(self):
        held = self._hold_note_puts()
        first = "Rapid one.\n"
        second = "Rapid two.\n"

        self._open_notes("Bible start.\n")
        self._set_note(first)
        self.page.keyboard.press("Control+s")
        route1, body1 = self._next_request(held)
        self.assertEqual(body1["text"], first)

        self._set_note(second)
        self.page.keyboard.press("Control+s")
        self.page.keyboard.press("Control+s")
        self._assert_no_pending_request(held, 300)
        self.assertEqual(len(self.requests), 1)

        route1.continue_()
        route2, body2 = self._next_request(held)
        self.assertEqual(body2["text"], second)
        self.assertEqual(len(self.requests), 2)
        route2.continue_()
        self._wait_status("Saved")
        self.assertEqual(self._server_note("bible", "overview"), second)

    def test_failed_save_keeps_draft_and_retry_persists_latest(self):
        failed = "Failed draft.\n"
        retry = "Retry latest.\n"
        attempts = []
        held = queue.Queue()

        def handler(route):
            if route.request.method != "PUT":
                route.continue_()
                return
            attempts.append(json.loads(route.request.post_data or "{}"))
            if len(attempts) == 1:
                route.fulfill(
                    status=500,
                    content_type="application/json",
                    body='{"error": "Disk full"}',
                )
            else:
                held.put(route)

        self.page.route(NOTE_SAVE_ROUTE, handler)
        self._open_notes("Bible start.\n")
        self._set_note(failed)
        self.page.keyboard.press("Control+s")
        self._wait_status("Save failed")
        self.assertEqual(self._draft(), failed)
        self.assertEqual(self._server_note("bible", "overview"), "Bible start.\n")

        self._set_note(retry)
        self.page.keyboard.press("Control+s")
        route, body = self._next_request(held)
        self.assertEqual(body["text"], retry)
        route.continue_()
        self._wait_status("Saved")
        self.page.wait_for_function(
            "(key) => localStorage.getItem(key) === null", arg=self._key()
        )
        self.assertEqual(self._server_note("bible", "overview"), retry)

    def test_empty_note_draft_recovers_after_interrupted_save(self):
        def handler(route):
            if route.request.method != "PUT":
                route.continue_()
                return
            route.fulfill(
                status=500,
                content_type="application/json",
                body='{"error": "Offline"}',
            )

        self.page.route(NOTE_SAVE_ROUTE, handler)
        self._open_notes("Bible start.\n")
        self._set_note("")
        self.page.keyboard.press("Control+s")
        self._wait_status("Save failed")
        self.assertEqual(self._draft(), "")
        self.assertEqual(self._server_note("bible", "overview"), "Bible start.\n")

        # Keep the failed route through reload: pagehide attempts a save, and
        # it must fail so the unsaved draft survives for recovery.
        self.page.reload()
        self._wait_loaded(self.initial)
        self.page.unroute(NOTE_SAVE_ROUTE)
        self._open_notes("")
        self._wait_status("Restored unsaved draft")

        self.page.keyboard.press("Control+s")
        self._wait_status("Saved")
        self.page.wait_for_function(
            "(key) => localStorage.getItem(key) === null", arg=self._key()
        )
        self.assertEqual(self._server_note("bible", "overview"), "")

    def test_switching_notes_flushes_save_and_isolates_files(self):
        held = self._hold_note_puts()
        self._open_notes("Bible start.\n")
        self._set_note("Bible edit.\n")
        self.page.keyboard.press("Control+s")
        route1, body1 = self._next_request(held)
        self.assertEqual(body1["text"], "Bible edit.\n")

        self.page.locator("#notes-list button", has_text="Maya").click()
        self._assert_no_pending_request(held, 300)
        self.assertEqual(self.page.input_value("#note-text"), "Bible edit.\n")

        route1.continue_()
        self._wait_note("Maya start.\n")
        self.assertEqual(self._server_note("bible", "overview"), "Bible edit.\n")
        self.assertEqual(self._server_note("characters", "maya"), "Maya start.\n")

        self._set_note("Maya edit.\n")
        self.page.keyboard.press("Control+s")
        route2, body2 = self._next_request(held)
        self.assertEqual(body2["text"], "Maya edit.\n")
        route2.continue_()
        self._wait_status("Saved")
        self.assertEqual(self._server_note("characters", "maya"), "Maya edit.\n")
        self.assertEqual(self._server_note("bible", "overview"), "Bible edit.\n")

    def test_switching_projects_flushes_pending_save(self):
        held = self._hold_note_puts()
        self._open_notes("Bible start.\n")
        self._set_note("A draft.\n")
        self.page.keyboard.press("Control+s")
        route1, body1 = self._next_request(held)
        self.assertEqual(body1["text"], "A draft.\n")

        self.page.click("#close-notes")
        self.page.locator(".project-item", has_text="Other Project").click()
        self._assert_no_pending_request(held, 300)

        route1.continue_()
        self.page.wait_for_function(
            "(expected) => document.querySelector('#project-title').value === "
            "'Other Project' && document.querySelector('#editor').value === expected",
            arg=self.other["script"],
        )
        self.assertEqual(self._server_note("bible", "overview"), "A draft.\n")
        self.page.wait_for_function(
            "(key) => localStorage.getItem(key) === null", arg=self._key()
        )

        self._open_notes("")
        self._set_note("B draft.\n")
        self.page.keyboard.press("Control+s")
        route2, body2 = self._next_request(held)
        self.assertEqual(body2["text"], "B draft.\n")
        route2.continue_()
        self._wait_status("Saved")

        self.page.click("#close-notes")
        self.page.locator(".project-item", has_text="Notes Test").click()
        self._wait_loaded(self.initial)
        self._open_notes("A draft.\n")
        self.assertEqual(self._server_note("bible", "overview"), "A draft.\n")

    def test_malformed_draft_is_discarded(self):
        key = self._key()
        self.page.evaluate(
            "(args) => localStorage.setItem(args.key, args.value)",
            {"key": key, "value": "{not valid json"},
        )
        self._open_notes("Bible start.\n")
        self.page.wait_for_function(
            "(key) => localStorage.getItem(key) === null", arg=key
        )

    def test_inaccessible_local_storage_does_not_break_saves(self):
        self._open_notes("Bible start.\n")
        self.page.evaluate(
            """() => {
              const proto = Storage.prototype;
              proto.getItem = function () { throw new Error('denied'); };
              proto.setItem = function () { throw new Error('denied'); };
              proto.removeItem = function () { throw new Error('denied'); };
            }"""
        )
        self._set_note("Saved without storage.\n")
        self.page.keyboard.press("Control+s")
        self._wait_status("Saved")
        self.assertEqual(self._server_note("bible", "overview"),
                         "Saved without storage.\n")


if __name__ == "__main__":
    unittest.main()

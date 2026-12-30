"""Browser regression tests for screenplay autosave concurrency.

These tests exercise the real UI and HTTP server. They require Playwright and
Chromium; when either is unavailable the class is skipped so the stdlib-only
test suite can still run unless ``LERQIO_REQUIRE_BROWSER_TESTS=1`` is set,
which turns those skips into failures for CI.
"""

import json
import os
import queue
import tempfile
import threading
import time
import unittest
import urllib.error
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

SAVE_ROUTE = "**/api/projects/*/script"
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


class AutosaveBrowserTests(unittest.TestCase):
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
        project = projects.create_project(self.workspace, "Autosave Test", "Jane")
        self.slug = project["slug"]
        self.initial = project["script"]
        self.server = app.make_server(self.workspace, "127.0.0.1", 0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:%d" % self.port
        self.page = self.browser.new_page()
        self._trace_started = browser_artifacts.start(self.page)
        self.page_errors = []
        self.page.on("pageerror", lambda error: self.page_errors.append(str(error)))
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
            "'Autosave Test' && document.querySelector('#editor').value === expected",
            arg=expected,
        )

    def _key(self):
        return "lerqio:draft:%s" % self.slug

    def _draft(self):
        return self.page.evaluate("(key) => localStorage.getItem(key)", self._key())

    def _seed_draft(self, text, key=None):
        self.page.evaluate(
            "(args) => localStorage.setItem(args.key, args.value)",
            {"key": key or self._key(), "value": text},
        )

    def _add_older_project(self, title="Other Project"):
        other = projects.create_project(self.workspace, title, "QA")
        old = time.time() - 60
        script = self.workspace / other["slug"] / projects.SCRIPT_FILE
        os.utime(script, (old, old))
        self.page.reload()
        self._wait_loaded(self.initial)
        return other

    def _set_editor(self, text):
        self.page.fill("#editor", text)

    def _wait_status(self, text):
        self.page.wait_for_function(
            "(expected) => document.querySelector('#save-status').textContent === expected",
            arg=text,
        )

    def _server_script(self, slug=None):
        url = "%s/api/projects/%s" % (self.base, slug or self.slug)
        with urllib.request.urlopen(url, timeout=5) as response:
            return json.loads(response.read().decode("utf-8"))["script"]

    def _server_history(self):
        url = "%s/api/projects/%s/history" % (self.base, self.slug)
        with urllib.request.urlopen(url, timeout=5) as response:
            return json.loads(response.read().decode("utf-8"))["history"]

    def _hold_saves(self):
        held = queue.Queue()

        def handler(route):
            self.requests.append(json.loads(route.request.post_data or "{}"))
            held.put(route)

        self.page.route(SAVE_ROUTE, handler)
        return held

    def _next_request(self, held, timeout=5):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                route = held.get_nowait()
                return route, json.loads(route.request.post_data or "{}")
            except queue.Empty:
                self.page.wait_for_timeout(25)
        self.fail("timed out waiting for a save request")

    def _assert_no_pending_request(self, held, wait_ms=300):
        self.page.wait_for_timeout(wait_ms)
        self.assertTrue(held.empty(), "save requests overlapped")

    # -- regression tests -------------------------------------------------

    def test_typing_during_save_keeps_newer_edit_and_draft_dirty(self):
        held = self._hold_saves()
        first = self.initial + "\nFirst edit.\n"
        second = self.initial + "\nSecond edit.\n"
        self.page.evaluate(
            "(key) => localStorage.setItem(key, 'Other project')",
            "lerqio:draft:other",
        )

        self._set_editor(first)
        self.page.click("#save-btn")
        route1, body1 = self._next_request(held)
        self.assertEqual(body1["script"], first)

        self._set_editor(second)
        self.assertEqual(self._draft(), second)
        self._wait_status("Unsaved…")
        self._assert_no_pending_request(held, 1000)

        route1.continue_()
        route2, body2 = self._next_request(held)
        self.assertEqual(body2["script"], second)
        self.assertEqual(self._draft(), second)
        self._wait_status("Unsaved…")
        self.assertEqual(self.page.input_value("#editor"), second)
        self.assertEqual(self._server_script(), first)

        route2.continue_()
        self._wait_status("Saved")
        self.page.wait_for_function(
            "(key) => localStorage.getItem(key) === null", arg=self._key()
        )
        self.assertEqual(self._server_script(), second)
        self.assertEqual(len(self._server_history()), 2)
        self.assertEqual(
            self.page.evaluate(
                "(key) => localStorage.getItem(key)", "lerqio:draft:other"
            ),
            "Other project",
        )

    def test_rapid_save_triggers_serialize_and_coalesce(self):
        held = self._hold_saves()
        text = self.initial + "\nRapid.\n"
        self._set_editor(text)
        self.page.click("#save-btn")
        route, body = self._next_request(held)
        self.assertEqual(body["script"], text)

        self.page.click("#save-btn")
        self.page.keyboard.press("Control+s")
        self.page.wait_for_timeout(300)
        self.assertEqual(len(self.requests), 1)
        self.assertTrue(held.empty())

        route.continue_()
        self._wait_status("Saved")
        self.page.wait_for_timeout(300)
        self.assertEqual(len(self.requests), 1)
        self.assertTrue(held.empty())
        self.assertEqual(self._server_script(), text)

    def test_rapid_triggers_with_newer_edits_persist_latest_revision(self):
        held = self._hold_saves()
        first = self.initial + "\nFirst.\n"
        second = self.initial + "\nSecond.\n"
        third = self.initial + "\nThird.\n"

        self._set_editor(first)
        self.page.click("#save-btn")
        route1, body1 = self._next_request(held)
        self.assertEqual(body1["script"], first)

        self._set_editor(second)
        self.page.click("#save-btn")
        self._set_editor(third)
        self.page.click("#save-btn")
        self._assert_no_pending_request(held, 300)

        route1.continue_()
        route2, body2 = self._next_request(held)
        self.assertEqual(body2["script"], third)
        self.assertEqual(self._draft(), third)
        route2.continue_()
        self._wait_status("Saved")
        self.assertEqual(self._server_script(), third)
        self.page.wait_for_function(
            "(key) => localStorage.getItem(key) === null", arg=self._key()
        )

    def test_failed_save_retains_draft_and_retry_persists_latest(self):
        failed = self.initial + "\nFailed edit.\n"
        retry = self.initial + "\nRetry latest.\n"
        attempts = []
        held = queue.Queue()

        def handler(route):
            attempts.append(json.loads(route.request.post_data or "{}"))
            if len(attempts) == 1:
                route.fulfill(
                    status=500,
                    content_type="application/json",
                    body='{"error": "Disk full"}',
                )
            else:
                held.put(route)

        self.page.route(SAVE_ROUTE, handler)
        self._set_editor(failed)
        self.page.keyboard.press("Control+s")
        self._wait_status("Save failed")
        self.assertEqual(self._draft(), failed)
        self.assertEqual(self._server_script(), self.initial)

        self._set_editor(retry)
        self.page.click("#save-btn")
        route, body = self._next_request(held)
        self.assertEqual(body["script"], retry)
        route.continue_()
        self._wait_status("Saved")
        self.page.wait_for_function(
            "(key) => localStorage.getItem(key) === null", arg=self._key()
        )
        self.assertEqual(self._server_script(), retry)

    def test_visibility_hidden_and_blur_during_pending_save_do_not_overlap(self):
        held = self._hold_saves()
        first = self.initial + "\nFirst.\n"
        second = self.initial + "\nSecond.\n"
        self._set_editor(first)
        self.page.click("#save-btn")
        route1, _ = self._next_request(held)

        self._set_editor(second)
        self.page.evaluate("document.querySelector('#editor').blur()")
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
        self.assertEqual(body2["script"], second)
        route2.continue_()
        self._wait_status("Saved")
        self.assertEqual(self._server_script(), second)
        self.page.wait_for_function(
            "(key) => localStorage.getItem(key) === null", arg=self._key()
        )

    def test_localstorage_recovery_after_interrupted_save(self):
        interrupted = self.initial + "\nInterrupted.\n"

        def handler(route):
            route.fulfill(
                status=500,
                content_type="application/json",
                body='{"error": "Offline"}',
            )

        self.page.route(SAVE_ROUTE, handler)
        self._set_editor(interrupted)
        self.page.click("#save-btn")
        self._wait_status("Save failed")
        self.assertEqual(self._draft(), interrupted)

        # Keep the failed route through reload: pagehide attempts a save, and
        # it must fail so the unsaved draft survives for recovery.
        self.page.reload()
        self._wait_loaded(interrupted)
        self.page.unroute(SAVE_ROUTE)
        self._wait_status("Restored unsaved draft")

        self.page.click("#save-btn")
        self._wait_status("Saved")
        self.assertEqual(self._server_script(), interrupted)
        self.page.wait_for_function(
            "(key) => localStorage.getItem(key) === null", arg=self._key()
        )

    def test_storage_read_failure_does_not_block_project_open(self):
        stale = self.initial + "\nUnreadable draft.\n"
        self._seed_draft(stale)
        self.page.add_init_script(
            """(() => {
              const proto = Storage.prototype;
              const original = proto.getItem;
              proto.getItem = function (key) {
                if (String(key).startsWith('lerqio:draft:')) {
                  throw new Error('denied');
                }
                return original.call(this, key);
              };
            })();"""
        )
        self.page.reload()
        self._wait_loaded(self.initial)
        self._wait_status("Saved")
        self.assertEqual(self.page.input_value("#editor"), self.initial)

        updated = self.initial + "\nEdited without storage read.\n"
        self._set_editor(updated)
        self.page.click("#save-btn")
        self._wait_status("Saved")
        self.assertEqual(self._server_script(), updated)
        self.assertEqual(self.page_errors, [])

    def test_storage_write_failure_does_not_interrupt_autosave(self):
        updated = self.initial + "\nAutosaved without storage.\n"
        self.page.evaluate(
            """() => {
              const proto = Storage.prototype;
              const original = proto.setItem;
              proto.setItem = function (key, value) {
                if (String(key).startsWith('lerqio:draft:')) {
                  throw new Error('denied');
                }
                return original.call(this, key, value);
              };
            }"""
        )
        self._set_editor(updated)
        self._wait_status("Unsaved…")
        self.assertEqual(self.page.input_value("#editor"), updated)
        self._wait_status("Saved")
        self.assertEqual(self._server_script(), updated)
        self.assertIsNone(self._draft())
        self.assertEqual(self.page_errors, [])

    def test_remove_failure_after_save_keeps_saved_result(self):
        updated = self.initial + "\nSaved despite cleanup failure.\n"
        self._set_editor(updated)
        self.assertEqual(self._draft(), updated)
        puts = []
        self.page.on(
            "request",
            lambda request: puts.append(request)
            if request.method == "PUT" and request.url.endswith("/script")
            else None,
        )
        self.page.evaluate(
            """() => {
              const proto = Storage.prototype;
              const original = proto.removeItem;
              proto.removeItem = function (key) {
                if (String(key).startsWith('lerqio:draft:')) {
                  throw new Error('denied');
                }
                return original.call(this, key);
              };
            }"""
        )
        self.page.click("#save-btn")
        self._wait_status("Saved")
        self.page.wait_for_timeout(1000)
        self.assertEqual(self._server_script(), updated)
        self.assertEqual(len(puts), 1)
        self.assertEqual(self._draft(), updated)
        self.assertEqual(self.page_errors, [])

    def test_remove_failure_after_delete_keeps_deletion_successful(self):
        draft = self.initial + "\nDraft before delete.\n"
        note_key = "lerqio:note-draft:%s:bible:overview" % self.slug
        self._seed_draft(draft)
        self._seed_draft('{"v": 1, "text": "Note draft"}', key=note_key)
        self.page.evaluate(
            """(draftKey) => {
              const proto = Storage.prototype;
              const original = proto.removeItem;
              proto.removeItem = function (key) {
                if (String(key) === draftKey) {
                  throw new Error('denied');
                }
                return original.call(this, key);
              };
            }""",
            self._key(),
        )
        self.page.click("#delete-project-btn")
        self.page.wait_for_selector("#delete-dialog[open]")
        self.page.click("#confirm-delete")
        self.page.wait_for_function(
            "() => document.querySelector('#editor').value === '' && "
            "document.querySelector('#project-title').value === 'No project' && "
            "document.querySelectorAll('.project-item').length === 0"
        )
        self.page.wait_for_function(
            "(key) => localStorage.getItem(key) === null", arg=note_key
        )
        self.assertFalse(
            self.page.locator("#delete-dialog").evaluate("(el) => el.open")
        )
        self.assertEqual(self._draft(), draft)
        self.assertEqual(self.page_errors, [])
        try:
            urllib.request.urlopen(
                "%s/api/projects/%s" % (self.base, self.slug), timeout=5
            )
        except urllib.error.HTTPError as err:
            self.assertEqual(err.code, 404)
            err.close()
        else:
            self.fail("deleted project should not be available")

    def test_storage_unavailable_during_project_switch(self):
        other = self._add_older_project()
        self.page.evaluate(
            """() => {
              const proto = Storage.prototype;
              proto.getItem = function () { throw new Error('denied'); };
              proto.setItem = function () { throw new Error('denied'); };
              proto.removeItem = function () { throw new Error('denied'); };
            }"""
        )
        updated = self.initial + "\nFlushed during switch.\n"
        self._set_editor(updated)
        self.page.locator(".project-item", has_text="Other Project").click()
        self.page.wait_for_function(
            "(expected) => document.querySelector('#project-title').value === "
            "'Other Project' && document.querySelector('#editor').value === expected",
            arg=other["script"],
        )
        self._wait_status("Saved")
        self.assertEqual(self._server_script(), updated)
        self.assertNotIn(updated, self.page.input_value("#editor"))
        self.assertEqual(self.page_errors, [])

    def test_stale_draft_is_flagged_and_not_auto_saved_over_server(self):
        newer = self.initial + "\nNewer server script.\n"
        stale = self.initial + "\nStale local draft.\n"
        projects.save_script(self.workspace, self.slug, newer, snapshot=True)
        self._seed_draft(stale)
        self.page.reload()
        self._wait_loaded(stale)
        self._wait_status("Restored unsaved draft")
        self.assertEqual(self._server_script(), newer)
        self.page.wait_for_timeout(1200)
        self.assertEqual(self._server_script(), newer)
        self.assertEqual(self.page.input_value("#editor"), stale)
        self.assertEqual(self.page_errors, [])


if __name__ == "__main__":
    unittest.main()

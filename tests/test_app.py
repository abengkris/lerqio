"""HTTP API tests for app.py.

Starts a real server on an ephemeral port with a temporary workspace.
"""

import http.client
import json
import os
import struct
import tempfile
import threading
import unittest
from pathlib import Path

import app
import fountain
import projects

MIXED_ENDING_SCRIPT = (
    b"Title: X\r\n"
    b"Author: Y\n"
    b"\r\n"
    b"INT. ROOM - DAY\n"
    b"\r\n"
    b"Action one.\r\n"
    b"Action two.\n"
)

LINE_ENDING_FIXTURES = {
    "lf": b"Title: X\nAuthor: Y\n\nINT. ROOM - DAY\n\nAction.\n",
    "crlf": b"Title: X\r\nAuthor: Y\r\n\r\nINT. ROOM - DAY\r\n\r\nAction.\r\n",
    "mixed": (b"Title: X\r\nAuthor: Y\n\r\nINT. ROOM - DAY\n"
              b"\r\nAction.\r\n"),
}


class ServerTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.workspace = Path(self.tmp.name).resolve()
        self.server = app.make_server(self.workspace, "127.0.0.1", 0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.tmp.cleanup()

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        hdrs = dict(headers or {})
        payload = None
        if body is not None:
            payload = json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        conn.request(method, path, body=payload, headers=hdrs)
        res = conn.getresponse()
        data = res.read()
        conn.close()
        return res.status, res.getheader("Content-Type"), data

    def json_request(self, method, path, body=None, headers=None):
        status, _, data = self.request(method, path, body, headers)
        return status, json.loads(data.decode("utf-8"))


class ApiTests(ServerTestBase):
    def test_index_served(self):
        status, ctype, data = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", ctype)
        self.assertIn(b"lerqio", data)
        self.assertIn(b'href="/static/favicon.svg"', data)
        self.assertIn(b'href="/static/apple-touch-icon.png"', data)

    def test_static_assets(self):
        for path, needle in (("/static/style.css", b"--ink"),
                             ("/static/app.js", b"lerqio"),
                             ("/manifest.json", b"lerqio"),
                             ("/static/favicon.svg", b"<svg"),
                             ("/favicon.ico", b"\x00\x00\x01\x00"),
                             ("/apple-touch-icon.png", b"\x89PNG")):
            status, _, data = self.request("GET", path)
            self.assertEqual(status, 200, path)
            self.assertIn(needle, data, path)

    def test_manifest_icons_resolve_with_expected_sizes(self):
        status, _, data = self.request("GET", "/manifest.json")
        self.assertEqual(status, 200)
        manifest = json.loads(data.decode("utf-8"))
        self.assertTrue(manifest["icons"])
        for icon in manifest["icons"]:
            status, ctype, body = self.request("GET", icon["src"])
            self.assertEqual(status, 200, icon["src"])
            self.assertIn(icon["type"], ctype, icon["src"])
            if icon["type"] == "image/png":
                width, height = struct.unpack(">II", body[16:24])
                self.assertEqual("%dx%d" % (width, height), icon["sizes"])

    def test_png_icons_have_expected_dimensions(self):
        for path, size in (("/static/icon-192.png", 192),
                           ("/static/icon-512.png", 512),
                           ("/static/apple-touch-icon.png", 180)):
            status, ctype, body = self.request("GET", path)
            self.assertEqual(status, 200, path)
            self.assertEqual(ctype, "image/png", path)
            width, height = struct.unpack(">II", body[16:24])
            self.assertEqual((width, height), (size, size), path)

    def test_static_path_traversal_blocked(self):
        status, _, _ = self.request("GET", "/static/../app.py")
        self.assertEqual(status, 404)

    def test_projects_list_empty(self):
        status, data = self.json_request("GET", "/api/projects")
        self.assertEqual(status, 200)
        self.assertEqual(data["projects"], [])

    def test_create_load_render(self):
        status, created = self.json_request(
            "POST", "/api/projects", {"title": "My Film", "author": "Jane"})
        self.assertEqual(status, 201)
        slug = created["slug"]
        self.assertEqual(slug, "my-film")
        self.assertEqual(created["title"], "My Film")

        status, loaded = self.json_request("GET", "/api/projects/%s" % slug)
        self.assertEqual(status, 200)
        self.assertIn("INT. LOCATION - DAY", loaded["script"])

        status, rendered = self.json_request("GET", "/api/projects/%s/render" % slug)
        self.assertEqual(status, 200)
        self.assertIn("scene-heading", rendered["html"])
        self.assertEqual(rendered["stats"]["scene_count"], 1)

    def test_duplicate_title_gets_unique_slug(self):
        self.json_request("POST", "/api/projects", {"title": "Same"})
        _, second = self.json_request("POST", "/api/projects", {"title": "Same"})
        self.assertEqual(second["slug"], "same-2")

    def test_create_requires_title(self):
        status, data = self.json_request("POST", "/api/projects", {"title": "  "})
        self.assertEqual(status, 400)
        self.assertIn("error", data)

    def test_save_script_creates_snapshot(self):
        _, created = self.json_request("POST", "/api/projects", {"title": "Draft"})
        slug = created["slug"]
        status, result = self.json_request(
            "PUT", "/api/projects/%s/script" % slug,
            {"script": "INT. NEW - DAY\n\nChanged.\n"})
        self.assertEqual(status, 200)
        self.assertTrue(result["saved"])

        _, history = self.json_request("GET", "/api/projects/%s/history" % slug)
        self.assertEqual(len(history["history"]), 1)

        _, project = self.json_request("GET", "/api/projects/%s" % slug)
        self.assertEqual(project["script"], "INT. NEW - DAY\n\nChanged.\n")

    def test_notes_bootstrap_and_save(self):
        _, created = self.json_request("POST", "/api/projects", {"title": "Notes"})
        slug = created["slug"]

        status, data = self.json_request("GET", "/api/projects/%s/notes" % slug)
        self.assertEqual(status, 200)
        names = [cat["name"] for cat in data["categories"]]
        self.assertEqual(names, list(projects.NOTE_CATEGORIES))
        for cat in data["categories"]:
            self.assertEqual(cat["entries"][0]["name"], projects.DEFAULT_NOTE)
            self.assertEqual(cat["entries"][0]["updated"], "")

        status, note = self.json_request(
            "GET", "/api/projects/%s/notes/characters/overview" % slug)
        self.assertEqual(status, 200)
        self.assertEqual(note["text"], "")

        status, result = self.json_request(
            "PUT", "/api/projects/%s/notes/characters/overview" % slug,
            {"text": "Maya - protagonist.\n"})
        self.assertEqual(status, 200)
        self.assertTrue(result["saved"])

        status, note = self.json_request(
            "GET", "/api/projects/%s/notes/characters/overview" % slug)
        self.assertEqual(status, 200)
        self.assertEqual(note["text"], "Maya - protagonist.\n")

        _, data = self.json_request("GET", "/api/projects/%s/notes" % slug)
        entries = data["categories"][1]["entries"]
        self.assertEqual(entries[0]["name"], "overview")
        self.assertGreater(entries[0]["size"], 0)

    def test_note_unknown_category(self):
        _, created = self.json_request("POST", "/api/projects", {"title": "Cat"})
        slug = created["slug"]
        status, data = self.json_request(
            "GET", "/api/projects/%s/notes/outline/overview" % slug)
        self.assertEqual(status, 400)
        self.assertIn("error", data)

    def test_note_bad_name_rejected(self):
        _, created = self.json_request("POST", "/api/projects", {"title": "Bad"})
        slug = created["slug"]
        status, _ = self.json_request(
            "GET", "/api/projects/%s/notes/characters/.." % slug)
        self.assertEqual(status, 400)

    def test_note_too_large(self):
        _, created = self.json_request("POST", "/api/projects", {"title": "Big"})
        slug = created["slug"]
        status, _ = self.json_request(
            "PUT", "/api/projects/%s/notes/world/overview" % slug,
            {"text": "x" * (projects.MAX_NOTE_BYTES + 1)})
        self.assertEqual(status, 413)

    def test_render_includes_outline(self):
        _, created = self.json_request("POST", "/api/projects", {"title": "Struct"})
        slug = created["slug"]
        status, data = self.json_request(
            "POST", "/api/projects/%s/render" % slug,
            {"script": "# Act One\n\n= Maya finds the letter.\n"})
        self.assertEqual(status, 200)
        self.assertEqual(data["stats"]["outline"][0]["type"], "section")
        self.assertEqual(data["stats"]["outline"][1]["type"], "synopsis")

    def test_render_accepts_unsaved_script(self):
        _, created = self.json_request("POST", "/api/projects", {"title": "Live"})
        slug = created["slug"]
        status, data = self.json_request(
            "POST", "/api/projects/%s/render" % slug,
            {"script": "INT. A - DAY\n\nOne.\n\nINT. B - NIGHT\n\nTwo.\n"})
        self.assertEqual(status, 200)
        self.assertEqual(data["stats"]["scene_count"], 2)
        self.assertIn("INT. B - NIGHT", data["html"])

    def test_restore_snapshot(self):
        _, created = self.json_request("POST", "/api/projects", {"title": "Restore"})
        slug = created["slug"]
        original = created["script"]
        self.json_request("PUT", "/api/projects/%s/script" % slug,
                          {"script": "INT. CHANGED - DAY\n\nChanged.\n"})
        _, history = self.json_request("GET", "/api/projects/%s/history" % slug)
        snapshot_id = history["history"][0]["id"]
        status, _ = self.json_request(
            "POST", "/api/projects/%s/restore" % slug, {"id": snapshot_id})
        self.assertEqual(status, 200)
        _, project = self.json_request("GET", "/api/projects/%s" % slug)
        self.assertEqual(project["script"], original)

    def test_export_formats(self):
        _, created = self.json_request("POST", "/api/projects", {"title": "Export"})
        slug = created["slug"]
        self.json_request("PUT", "/api/projects/%s/script" % slug,
                          {"script": "INT. ROOM - DAY #1#\n\nAction.\n\n"
                                     "ADAM\nHello.\n\nEVE ^\nHi.\n\nADAM ^\nHey.\n"})

        status, ctype, data = self.request(
            "GET", "/api/projects/%s/export?format=fountain" % slug)
        self.assertEqual(status, 200)
        self.assertIn("text/plain", ctype)
        self.assertIn(b"INT. ROOM - DAY", data)

        status, ctype, data = self.request(
            "GET", "/api/projects/%s/export?format=html" % slug)
        self.assertEqual(status, 200)
        self.assertIn("text/html", ctype)
        self.assertIn(b"<!DOCTYPE html>", data)

        status, ctype, data = self.request(
            "GET", "/api/projects/%s/export?format=fdx" % slug)
        self.assertEqual(status, 200)
        self.assertIn("application/xml", ctype)
        self.assertIn(b"<FinalDraft", data)
        self.assertIn(b"DualDialogue", data)

        status, _, _ = self.request(
            "GET", "/api/projects/%s/export?format=bogus" % slug)
        self.assertEqual(status, 400)

    def test_fountain_export_preserves_line_endings_bytes(self):
        for name, source in LINE_ENDING_FIXTURES.items():
            with self.subTest(name=name):
                _, created = self.json_request(
                    "POST", "/api/projects", {"title": "EOL %s" % name})
                slug = created["slug"]
                path = self.workspace / slug / projects.SCRIPT_FILE
                path.write_bytes(source)

                status, _, data = self.request(
                    "GET", "/api/projects/%s/export?format=fountain" % slug)
                self.assertEqual(status, 200)
                self.assertEqual(data, source)

                _, project = self.json_request(
                    "GET", "/api/projects/%s" % slug)
                self.assertEqual(project["script"].encode("utf-8"), source)

                status, rendered = self.json_request(
                    "GET", "/api/projects/%s/render" % slug)
                self.assertEqual(status, 200)
                self.assertEqual(rendered["stats"]["scene_count"], 1)

                edited = source.decode("utf-8").replace(
                    "Action.", "Edited action.")
                status, result = self.json_request(
                    "PUT", "/api/projects/%s/script" % slug,
                    {"script": edited})
                self.assertEqual(status, 200)
                self.assertTrue(result["saved"])
                expected = edited.encode("utf-8")
                self.assertEqual(path.read_bytes(), expected)

                status, _, exported = self.request(
                    "GET", "/api/projects/%s/export?format=fountain" % slug)
                self.assertEqual(status, 200)
                self.assertEqual(exported, expected)

    def test_delete_project_moves_to_trash(self):
        _, created = self.json_request("POST", "/api/projects", {"title": "Gone"})
        slug = created["slug"]
        projects.save_note(self.workspace, slug, "world", "overview", "Rain.")
        status, data = self.json_request("DELETE", "/api/projects/%s" % slug)
        self.assertEqual(status, 200)
        self.assertTrue(data["deleted"])
        status, _ = self.json_request("GET", "/api/projects/%s" % slug)
        self.assertEqual(status, 404)
        trashed = list((self.workspace / projects.TRASH_DIR).iterdir())
        self.assertEqual(len(trashed), 1)
        self.assertTrue(trashed[0].name.startswith(slug + "-"))
        for name in ("project.json", "script.fountain", "notes", "history"):
            self.assertTrue((trashed[0] / name).exists(), name)

    def test_update_meta(self):
        _, created = self.json_request("POST", "/api/projects", {"title": "Old"})
        slug = created["slug"]
        status, meta = self.json_request(
            "PUT", "/api/projects/%s/meta" % slug,
            {"title": "New", "author": "Jane", "target_minutes": 90,
             "bogus": "ignored"})
        self.assertEqual(status, 200)
        self.assertEqual(meta["title"], "New")
        self.assertEqual(meta["author"], "Jane")
        self.assertEqual(meta["target_minutes"], 90)
        self.assertNotIn("bogus", meta)
        _, loaded = self.json_request("GET", "/api/projects/%s" % slug)
        self.assertEqual(loaded["title"], "New")
        self.assertEqual(loaded["slug"], slug)

    def test_update_meta_validation(self):
        _, created = self.json_request("POST", "/api/projects", {"title": "Check"})
        slug = created["slug"]
        for body, expected in (({"title": "  "}, 400),
                               ({"target_minutes": "abc"}, 400)):
            status, _ = self.json_request(
                "PUT", "/api/projects/%s/meta" % slug, body)
            self.assertEqual(status, expected, body)
        status, _ = self.json_request(
            "PUT", "/api/projects/nope/meta", {"title": "X"})
        self.assertEqual(status, 404)

    def test_bad_json_body(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("POST", "/api/projects", body=b"{not json",
                     headers={"Content-Type": "application/json"})
        res = conn.getresponse()
        self.assertEqual(res.status, 400)
        res.read()
        conn.close()

    def test_invalid_slug_rejected(self):
        status, _ = self.json_request("GET", "/api/projects/BAD_SLUG")
        self.assertEqual(status, 400)
        status, _ = self.json_request("GET", "/api/projects/..%2Fetc")
        self.assertIn(status, (400, 404))


class AuthTests(unittest.TestCase):
    """Non-loopback access requires the token issued with --host."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.workspace = Path(self.tmp.name)
        self.ctx = app.AppContext(self.workspace, token="secret-token",
                                  allow_remote=True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_loopback_allowed_without_token(self):
        handler = object.__new__(app.Handler)
        handler.server = type("S", (), {"ctx": self.ctx})()
        handler.client_address = ("127.0.0.1", 1234)
        handler.headers = {}
        self.assertTrue(handler._authorised())

    def test_remote_rejected_without_token(self):
        handler = object.__new__(app.Handler)
        handler.server = type("S", (), {"ctx": self.ctx})()
        handler.client_address = ("192.168.1.50", 1234)
        handler.headers = {}
        self.assertFalse(handler._authorised())

    def test_remote_allowed_with_bearer(self):
        handler = object.__new__(app.Handler)
        handler.server = type("S", (), {"ctx": self.ctx})()
        handler.client_address = ("192.168.1.50", 1234)
        handler.headers = {"Authorization": "Bearer secret-token"}
        self.assertTrue(handler._authorised())

    def test_remote_allowed_with_cookie(self):
        handler = object.__new__(app.Handler)
        handler.server = type("S", (), {"ctx": self.ctx})()
        handler.client_address = ("192.168.1.50", 1234)
        handler.headers = {"Cookie": "lerqio_token=secret-token"}
        self.assertTrue(handler._authorised())


class ProjectStorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()

    def tearDown(self):
        self.tmp.cleanup()

    def test_slugify(self):
        self.assertEqual(projects.slugify("My Film!"), "my-film")
        self.assertEqual(projects.slugify("  "), "untitled")

    def test_validate_slug(self):
        for bad in ("", "../x", "a/b", "UPPER", "-start", "a" * 80):
            with self.assertRaises(projects.ProjectError):
                projects.validate_slug(bad)

    def test_history_capped(self):
        project = projects.create_project(self.root, "Cap")
        slug = project["slug"]
        for i in range(projects.MAX_SNAPSHOTS + 5):
            projects.save_script(self.root, slug, "Action %d.\n" % i)
        self.assertEqual(len(projects.list_history(self.root, slug)),
                         projects.MAX_SNAPSHOTS)

    def test_snapshot_id_validation(self):
        project = projects.create_project(self.root, "Ids")
        with self.assertRaises(projects.ProjectError):
            projects.read_snapshot(self.root, project["slug"], "../../x")

    def test_history_accepts_collision_suffix(self):
        project = projects.create_project(self.root, "Collision")
        slug = project["slug"]
        history = self.root / slug / projects.HISTORY_DIR
        snapshot_id = "20260101-000000-000-1"
        (history / ("%s.fountain" % snapshot_id)).write_text(
            "Old.\n", encoding="utf-8")
        ids = [item["id"] for item in projects.list_history(self.root, slug)]
        self.assertIn(snapshot_id, ids)
        self.assertEqual(
            projects.read_snapshot(self.root, slug, snapshot_id), "Old.\n")

    def test_note_path_validation(self):
        project = projects.create_project(self.root, "NotePaths")
        slug = project["slug"]
        for category, entry in (("outline", "overview"),
                                ("characters", "../x"),
                                ("characters", "UPPER")):
            with self.assertRaises(projects.ProjectError):
                projects.save_note(self.root, slug, category, entry, "x")

    def test_reserved_trash_slug_avoided(self):
        project = projects.create_project(self.root, "Trash")
        self.assertEqual(project["slug"], "trash-2")
        self.assertEqual(projects.list_projects(self.root)[0]["slug"], "trash-2")

    def test_note_stays_inside_notes_folder(self):
        project = projects.create_project(self.root, "NoteDir")
        slug = project["slug"]
        projects.save_note(self.root, slug, "bible", "overview", "Hello.")
        path = self.root / slug / projects.NOTES_DIR / "bible" / "overview.md"
        self.assertTrue(path.is_file())
        self.assertEqual(path.read_text(encoding="utf-8"), "Hello.")

    @unittest.skipUnless(hasattr(os, "symlink"), "symlinks unavailable")
    def test_symlinked_notes_directory_rejected(self):
        project = projects.create_project(self.root, "NotesLink")
        slug = project["slug"]
        outside = self.root / "outside-notes"
        outside.mkdir()
        try:
            os.symlink(outside, self.root / slug / projects.NOTES_DIR)
        except OSError as exc:
            self.skipTest("cannot create symlink: %s" % exc)
        with self.assertRaises(projects.ProjectError):
            projects.list_notes(self.root, slug)
        with self.assertRaises(projects.ProjectError):
            projects.save_note(self.root, slug, "bible", "overview", "nope")

    @unittest.skipUnless(hasattr(os, "symlink"), "symlinks unavailable")
    def test_symlinked_note_category_rejected(self):
        project = projects.create_project(self.root, "CategoryLink")
        slug = project["slug"]
        outside = self.root / "outside-category"
        outside.mkdir()
        target = outside / "overview.md"
        target.write_text("outside", encoding="utf-8")
        notes = self.root / slug / projects.NOTES_DIR
        notes.mkdir()
        try:
            os.symlink(outside, notes / "characters")
        except OSError as exc:
            self.skipTest("cannot create symlink: %s" % exc)
        with self.assertRaises(projects.ProjectError):
            projects.read_note(self.root, slug, "characters", "overview")
        with self.assertRaises(projects.ProjectError):
            projects.save_note(self.root, slug, "characters", "overview", "nope")
        with self.assertRaises(projects.ProjectError):
            projects.list_notes(self.root, slug)
        self.assertEqual(target.read_text(encoding="utf-8"), "outside")

    @unittest.skipUnless(hasattr(os, "symlink"), "symlinks unavailable")
    def test_symlinked_note_file_rejected(self):
        project = projects.create_project(self.root, "FileLink")
        slug = project["slug"]
        outside = self.root / "outside-file.md"
        outside.write_text("outside", encoding="utf-8")
        category = self.root / slug / projects.NOTES_DIR / "characters"
        category.mkdir(parents=True)
        try:
            os.symlink(outside, category / "overview.md")
        except OSError as exc:
            self.skipTest("cannot create symlink: %s" % exc)
        with self.assertRaises(projects.ProjectError):
            projects.read_note(self.root, slug, "characters", "overview")
        with self.assertRaises(projects.ProjectError):
            projects.save_note(self.root, slug, "characters", "overview", "nope")
        listed = projects.list_notes(self.root, slug)
        characters = [c for c in listed if c["name"] == "characters"][0]
        self.assertEqual([e["name"] for e in characters["entries"]],
                         [projects.DEFAULT_NOTE])
        self.assertEqual(outside.read_text(encoding="utf-8"), "outside")

    def test_note_category_path_must_be_directory(self):
        project = projects.create_project(self.root, "CategoryFile")
        slug = project["slug"]
        notes = self.root / slug / projects.NOTES_DIR
        notes.mkdir()
        (notes / "world").write_text("not a directory", encoding="utf-8")
        with self.assertRaises(projects.ProjectError):
            projects.save_note(self.root, slug, "world", "overview", "x")

    def test_script_line_endings_preserved_across_load_save(self):
        for name, source in LINE_ENDING_FIXTURES.items():
            with self.subTest(name=name):
                project = projects.create_project(
                    self.root, "Storage EOL %s" % name)
                slug = project["slug"]
                script_path = self.root / slug / projects.SCRIPT_FILE
                script_path.write_bytes(source)

                loaded = projects.load_project(self.root, slug)["script"]
                self.assertEqual(loaded.encode("utf-8"), source)

                parsed = fountain.parse(loaded)
                self.assertEqual(parsed.title_page["title"], ["X"])
                self.assertEqual(parsed.title_page["authors"], ["Y"])
                self.assertEqual(
                    [e.type for e in parsed.elements],
                    ["Scene Heading", "Action"])
                self.assertEqual(parsed.elements[1].text, "Action.")

                result = projects.save_script(
                    self.root, slug, loaded, snapshot=False)
                self.assertFalse(result["saved"])
                self.assertEqual(script_path.read_bytes(), source)

                edited = loaded.replace("Action.", "Edited action.")
                result = projects.save_script(
                    self.root, slug, edited, snapshot=False)
                self.assertTrue(result["saved"])
                expected = edited.encode("utf-8")
                self.assertEqual(script_path.read_bytes(), expected)
                reloaded = projects.load_project(self.root, slug)["script"]
                self.assertEqual(reloaded.encode("utf-8"), expected)

                if name == "crlf":
                    normalized = edited.replace("\r\n", "\n")
                    result = projects.save_script(
                        self.root, slug, normalized, snapshot=False)
                    self.assertFalse(result["saved"])
                    self.assertEqual(script_path.read_bytes(), expected)
                    self.assertEqual(
                        projects.load_project(self.root, slug)["script"],
                        edited)

    def test_mixed_line_endings_normalized_noop_is_byte_identical(self):
        project = projects.create_project(self.root, "Mixed noop")
        slug = project["slug"]
        script_path = self.root / slug / projects.SCRIPT_FILE
        script_path.write_bytes(MIXED_ENDING_SCRIPT)
        loaded = projects.load_project(self.root, slug)["script"]
        normalized = loaded.replace("\r\n", "\n")
        self.assertNotEqual(normalized, loaded)

        result = projects.save_script(
            self.root, slug, normalized, snapshot=False)
        self.assertFalse(result["saved"])
        self.assertEqual(script_path.read_bytes(), MIXED_ENDING_SCRIPT)
        self.assertEqual(
            projects.load_project(self.root, slug)["script"], loaded)

    def test_mixed_line_endings_edit_preserves_unchanged_endings(self):
        project = projects.create_project(self.root, "Mixed edit")
        slug = project["slug"]
        script_path = self.root / slug / projects.SCRIPT_FILE
        script_path.write_bytes(MIXED_ENDING_SCRIPT)
        loaded = projects.load_project(self.root, slug)["script"]

        submitted = loaded.replace("\r\n", "\n")
        submitted = submitted.replace("Action one.", "Action one, edited.")
        submitted = submitted + "Extra action.\n"
        result = projects.save_script(
            self.root, slug, submitted, snapshot=False)
        self.assertTrue(result["saved"])

        expected = (
            b"Title: X\r\n"
            b"Author: Y\n"
            b"\r\n"
            b"INT. ROOM - DAY\n"
            b"\r\n"
            b"Action one, edited.\r\n"
            b"Action two.\n"
            b"Extra action.\n"
        )
        self.assertEqual(script_path.read_bytes(), expected)
        self.assertEqual(projects.load_project(self.root, slug)["script"],
                         expected.decode("utf-8"))

        # Saving the reconciled text again must not change the file.
        result = projects.save_script(
            self.root, slug, expected.decode("utf-8"), snapshot=False)
        self.assertFalse(result["saved"])
        self.assertEqual(script_path.read_bytes(), expected)

    def test_mixed_line_endings_middle_line_deletion_preserves_unchanged_endings(
            self):
        original = (
            b"Title: X\r\n"
            b"Author: Y\n"
            b"\r\n"
            b"INT. ROOM - DAY\n"
            b"Action one.\r\n"
            b"Action to delete.\n"
            b"Action three.\r\n"
            b"Action four.\n"
        )
        expected = (
            b"Title: X\r\n"
            b"Author: Y\n"
            b"\r\n"
            b"INT. ROOM - DAY\n"
            b"Action one.\r\n"
            b"Action three.\r\n"
            b"Action four.\n"
        )
        project = projects.create_project(self.root, "Mixed delete")
        slug = project["slug"]
        script_path = self.root / slug / projects.SCRIPT_FILE
        script_path.write_bytes(original)

        loaded = projects.load_project(self.root, slug)["script"]
        submitted = loaded.replace("\r\n", "\n")
        submitted = submitted.replace("Action to delete.\n", "")
        self.assertNotIn("Action to delete.", submitted)

        result = projects.save_script(
            self.root, slug, submitted, snapshot=False)
        self.assertTrue(result["saved"])
        stored = script_path.read_bytes()
        self.assertEqual(stored, expected)
        self.assertEqual(projects.load_project(self.root, slug)["script"],
                         expected.decode("utf-8"))

        result = projects.save_script(
            self.root, slug, stored.decode("utf-8"), snapshot=False)
        self.assertFalse(result["saved"])
        self.assertEqual(script_path.read_bytes(), expected)

    def test_mixed_line_endings_repeated_identical_lines_preserve_endings(self):
        original = (
            b"INT. ROOM - DAY\r\n"
            b"Action repeated.\r\n"
            b"Action middle.\n"
            b"Action repeated.\n"
            b"Action final.\r\n"
        )
        expected = (
            b"INT. ROOM - DAY\r\n"
            b"Action repeated.\r\n"
            b"Action middle, edited.\r\n"
            b"Action repeated.\n"
            b"Action final.\r\n"
        )
        project = projects.create_project(self.root, "Mixed repeat")
        slug = project["slug"]
        script_path = self.root / slug / projects.SCRIPT_FILE
        script_path.write_bytes(original)

        loaded = projects.load_project(self.root, slug)["script"]
        submitted = loaded.replace("\r\n", "\n")
        submitted = submitted.replace("Action middle.",
                                      "Action middle, edited.")
        self.assertIn("Action middle, edited.", submitted)

        result = projects.save_script(
            self.root, slug, submitted, snapshot=False)
        self.assertTrue(result["saved"])
        stored = script_path.read_bytes()
        self.assertEqual(stored, expected)
        self.assertEqual(stored.count(b"Action repeated."), 2)
        self.assertEqual(projects.load_project(self.root, slug)["script"],
                         expected.decode("utf-8"))

        result = projects.save_script(
            self.root, slug, stored.decode("utf-8"), snapshot=False)
        self.assertFalse(result["saved"])
        self.assertEqual(script_path.read_bytes(), expected)


if __name__ == "__main__":
    unittest.main()

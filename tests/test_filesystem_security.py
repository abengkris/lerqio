"""Filesystem boundary and TOCTOU regression tests for projects.py.

All tests use isolated temporary workspaces and place attacker-controlled
targets outside the workspace so escaping operations are observable without
touching real user data.
"""

import os
import socket
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import projects

class FilesystemSecurityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.workspace = self.base / "workspace"
        self.workspace.mkdir()
        self.outside = self.base / "outside"
        self.outside.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    # -- helpers ----------------------------------------------------------

    def symlink_or_skip(self, target, link):
        if not hasattr(os, "symlink"):
            self.skipTest("symlinks unavailable")
        try:
            os.symlink(str(target), str(link))
        except (OSError, NotImplementedError) as exc:
            self.skipTest("cannot create symlink: %s" % exc)

    def fifo_or_skip(self, path):
        if not hasattr(os, "mkfifo"):
            self.skipTest("mkfifo unavailable")
        try:
            os.mkfifo(str(path))
        except OSError as exc:
            self.skipTest("cannot create FIFO: %s" % exc)

    def create(self, title="Security Project"):
        return projects.create_project(self.workspace, title)

    def project_path(self, slug):
        return self.workspace / slug

    # -- workspace and project containment --------------------------------

    def test_symlinked_workspace_rejected_by_storage(self):
        real = self.base / "real-workspace"
        real.mkdir()
        link = self.base / "workspace-link"
        self.symlink_or_skip(real, link)
        with self.assertRaises(projects.ProjectError):
            projects.create_project(link, "Blocked")
        with self.assertRaises(projects.ProjectError):
            projects.list_projects(link)
        self.assertEqual(list(real.iterdir()), [])

    def test_workspace_root_resolves_symlink_override_safely(self):
        real = self.base / "real-workspace"
        real.mkdir()
        link = self.base / "workspace-link"
        self.symlink_or_skip(real, link)
        resolved = projects.workspace_root(str(link))
        self.assertEqual(resolved, real.resolve())
        project = projects.create_project(resolved, "Allowed")
        self.assertTrue(
            (real / project["slug"] / projects.SCRIPT_FILE).is_file())
        self.assertTrue(link.is_symlink())

    def test_symlinked_project_directory_rejected_and_target_untouched(self):
        project = self.create()
        slug = project["slug"]
        target = self.outside / "moved-project"
        os.rename(str(self.project_path(slug)), str(target))
        self.symlink_or_skip(target, self.project_path(slug))
        original = (target / projects.SCRIPT_FILE).read_text(encoding="utf-8")
        with self.assertRaises(projects.ProjectError):
            projects.load_project(self.workspace, slug)
        with self.assertRaises(projects.ProjectError):
            projects.save_script(self.workspace, slug, "Overwrite.\n")
        with self.assertRaises(projects.ProjectError):
            projects.update_meta(self.workspace, slug, {"title": "Changed"})
        with self.assertRaises(projects.ProjectError):
            projects.delete_project(self.workspace, slug)
        self.assertEqual(projects.list_projects(self.workspace), [])
        self.assertTrue(target.is_dir())
        self.assertEqual(
            (target / projects.SCRIPT_FILE).read_text(encoding="utf-8"),
            original)

    def test_project_path_file_rejected(self):
        (self.workspace / "not-a-dir").write_text("x", encoding="utf-8")
        with self.assertRaises(projects.ProjectError):
            projects.load_project(self.workspace, "not-a-dir")
        with self.assertRaises(projects.ProjectError):
            projects.delete_project(self.workspace, "not-a-dir")
        self.assertEqual(projects.list_projects(self.workspace), [])

    # -- metadata and screenplay ------------------------------------------

    def test_symlinked_project_metadata_rejected_and_target_untouched(self):
        project = self.create()
        slug = project["slug"]
        target = self.outside / "project.json"
        target.write_text('{"title": "Outside"}', encoding="utf-8")
        meta = self.project_path(slug) / projects.PROJECT_FILE
        meta.unlink()
        self.symlink_or_skip(target, meta)
        with self.assertRaises(projects.ProjectError):
            projects.load_project(self.workspace, slug)
        with self.assertRaises(projects.ProjectError):
            projects.update_meta(self.workspace, slug, {"title": "Changed"})
        self.assertEqual(projects.list_projects(self.workspace), [])
        self.assertEqual(target.read_text(encoding="utf-8"),
                         '{"title": "Outside"}')

    def test_symlinked_screenplay_rejected_and_target_untouched(self):
        project = self.create()
        slug = project["slug"]
        target = self.outside / "outside.fountain"
        target.write_text("OUTSIDE\n", encoding="utf-8")
        script = self.project_path(slug) / projects.SCRIPT_FILE
        script.unlink()
        self.symlink_or_skip(target, script)
        with self.assertRaises(projects.ProjectError):
            projects.load_project(self.workspace, slug)
        with self.assertRaises(projects.ProjectError):
            projects.save_script(self.workspace, slug, "Overwrite.\n")
        self.assertEqual(projects.list_projects(self.workspace), [])
        self.assertEqual(list(
            (self.project_path(slug) / projects.HISTORY_DIR).iterdir()), [])
        self.assertEqual(target.read_text(encoding="utf-8"), "OUTSIDE\n")

    def test_script_directory_rejected(self):
        project = self.create()
        slug = project["slug"]
        script = self.project_path(slug) / projects.SCRIPT_FILE
        script.unlink()
        script.mkdir()
        with self.assertRaises(projects.ProjectError):
            projects.load_project(self.workspace, slug)
        with self.assertRaises(projects.ProjectError):
            projects.save_script(self.workspace, slug, "Overwrite.\n")
        self.assertEqual(projects.list_projects(self.workspace), [])

    def test_script_fifo_rejected_without_blocking(self):
        project = self.create()
        slug = project["slug"]
        script = self.project_path(slug) / projects.SCRIPT_FILE
        script.unlink()
        self.fifo_or_skip(script)
        with self.assertRaises(projects.ProjectError):
            projects.load_project(self.workspace, slug)
        with self.assertRaises(projects.ProjectError):
            projects.save_script(self.workspace, slug, "Overwrite.\n")
        self.assertEqual(projects.list_projects(self.workspace), [])

    def test_script_socket_rejected(self):
        if not hasattr(socket, "AF_UNIX"):
            self.skipTest("Unix sockets unavailable")
        project = self.create()
        slug = project["slug"]
        script = self.project_path(slug) / projects.SCRIPT_FILE
        script.unlink()
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            try:
                sock.bind(str(script))
            except OSError as exc:
                self.skipTest("cannot bind Unix socket: %s" % exc)
            with self.assertRaises(projects.ProjectError):
                projects.load_project(self.workspace, slug)
            with self.assertRaises(projects.ProjectError):
                projects.save_script(self.workspace, slug, "Overwrite.\n")
            self.assertEqual(projects.list_projects(self.workspace), [])
        finally:
            sock.close()

    def test_metadata_directory_rejected(self):
        project = self.create()
        slug = project["slug"]
        meta = self.project_path(slug) / projects.PROJECT_FILE
        meta.unlink()
        meta.mkdir()
        with self.assertRaises(projects.ProjectError):
            projects.load_project(self.workspace, slug)
        with self.assertRaises(projects.ProjectError):
            projects.update_meta(self.workspace, slug, {"title": "Changed"})
        self.assertEqual(projects.list_projects(self.workspace), [])

    # -- history ----------------------------------------------------------

    def test_symlinked_history_directory_rejected_and_target_untouched(self):
        project = self.create()
        slug = project["slug"]
        history = self.project_path(slug) / projects.HISTORY_DIR
        target = self.outside / "history"
        target.mkdir()
        snapshot = target / "20240101-000000-000.fountain"
        snapshot.write_text("OUTSIDE\n", encoding="utf-8")
        history.rmdir()
        self.symlink_or_skip(target, history)
        original = (self.project_path(slug) / projects.SCRIPT_FILE).read_text(
            encoding="utf-8")
        with self.assertRaises(projects.ProjectError):
            projects.list_history(self.workspace, slug)
        with self.assertRaises(projects.ProjectError):
            projects.read_snapshot(self.workspace, slug,
                                   "20240101-000000-000")
        with self.assertRaises(projects.ProjectError):
            projects.restore_snapshot(self.workspace, slug,
                                      "20240101-000000-000")
        with self.assertRaises(projects.ProjectError):
            projects.save_script(self.workspace, slug, "Overwrite.\n")
        self.assertEqual(snapshot.read_text(encoding="utf-8"), "OUTSIDE\n")
        self.assertEqual(list(target.iterdir()), [snapshot])
        self.assertEqual(
            (self.project_path(slug) / projects.SCRIPT_FILE).read_text(
                encoding="utf-8"),
            original)

    def test_symlinked_snapshot_rejected_and_target_untouched(self):
        project = self.create()
        slug = project["slug"]
        snapshot_id = "20240101-000000-000"
        target = self.outside / "snapshot.fountain"
        target.write_text("OUTSIDE\n", encoding="utf-8")
        link = (self.project_path(slug) / projects.HISTORY_DIR /
                (snapshot_id + projects.SNAPSHOT_SUFFIX))
        self.symlink_or_skip(target, link)
        self.assertEqual(projects.list_history(self.workspace, slug), [])
        with self.assertRaises(projects.ProjectError):
            projects.read_snapshot(self.workspace, slug, snapshot_id)
        with self.assertRaises(projects.ProjectError):
            projects.restore_snapshot(self.workspace, slug, snapshot_id)
        projects.save_script(self.workspace, slug, "New.\n")
        self.assertEqual(target.read_text(encoding="utf-8"), "OUTSIDE\n")
        self.assertTrue(link.is_symlink())

    def test_history_directory_file_rejected(self):
        project = self.create()
        slug = project["slug"]
        history = self.project_path(slug) / projects.HISTORY_DIR
        history.rmdir()
        history.write_text("not a directory", encoding="utf-8")
        script = self.project_path(slug) / projects.SCRIPT_FILE
        original = script.read_text(encoding="utf-8")
        with self.assertRaises(projects.ProjectError):
            projects.list_history(self.workspace, slug)
        with self.assertRaises(projects.ProjectError):
            projects.read_snapshot(self.workspace, slug,
                                   "20240101-000000-000")
        with self.assertRaises(projects.ProjectError):
            projects.save_script(self.workspace, slug, "Overwrite.\n")
        self.assertEqual(script.read_text(encoding="utf-8"), original)

    def test_history_collision_suffix_is_listed_and_readable(self):
        project = self.create()
        slug = project["slug"]
        history = self.project_path(slug) / projects.HISTORY_DIR
        snapshot_id = "20260101-000000-000-1"
        (history / ("%s.fountain" % snapshot_id)).write_text(
            "Old.\n", encoding="utf-8")
        ids = [item["id"] for item in projects.list_history(self.workspace, slug)]
        self.assertIn(snapshot_id, ids)
        self.assertEqual(
            projects.read_snapshot(self.workspace, slug, snapshot_id),
            "Old.\n")

    # -- notes ------------------------------------------------------------

    def test_note_file_directory_rejected(self):
        project = self.create()
        slug = project["slug"]
        projects.save_note(self.workspace, slug, "bible", "overview", "Start.\n")
        note = (self.project_path(slug) / projects.NOTES_DIR / "bible" /
                "overview.md")
        note.unlink()
        note.mkdir()
        with self.assertRaises(projects.ProjectError):
            projects.read_note(self.workspace, slug, "bible", "overview")
        with self.assertRaises(projects.ProjectError):
            projects.save_note(self.workspace, slug, "bible", "overview", "New.\n")
        listed = projects.list_notes(self.workspace, slug)
        bible = [c for c in listed if c["name"] == "bible"][0]
        self.assertEqual([e["name"] for e in bible["entries"]],
                         [projects.DEFAULT_NOTE])

    def test_note_category_fifo_rejected(self):
        project = self.create()
        slug = project["slug"]
        notes = self.project_path(slug) / projects.NOTES_DIR
        notes.mkdir()
        self.fifo_or_skip(notes / "bible")
        with self.assertRaises(projects.ProjectError):
            projects.read_note(self.workspace, slug, "bible", "overview")
        with self.assertRaises(projects.ProjectError):
            projects.save_note(self.workspace, slug, "bible", "overview", "x")
        with self.assertRaises(projects.ProjectError):
            projects.list_notes(self.workspace, slug)

    # -- path traversal ---------------------------------------------------

    def test_path_traversal_rejected(self):
        project = self.create()
        slug = project["slug"]
        for bad in ("../outside", "..", "a/b", "bad_slug", "trash/../x"):
            with self.assertRaises(projects.ProjectError):
                projects.load_project(self.workspace, bad)
            with self.assertRaises(projects.ProjectError):
                projects.delete_project(self.workspace, bad)
        with self.assertRaises(projects.ProjectError):
            projects.save_note(self.workspace, slug, "bible", "../escape", "x")
        with self.assertRaises(projects.ProjectError):
            projects.read_note(self.workspace, slug, "../bible", "overview")
        with self.assertRaises(projects.ProjectError):
            projects.read_snapshot(self.workspace, slug, "../../etc/passwd")
        self.assertEqual(list(self.outside.iterdir()), [])

    # -- deletion and trash -----------------------------------------------

    def test_delete_project_with_symlink_inside_preserves_target(self):
        project = self.create()
        slug = project["slug"]
        target = self.outside / "keep"
        target.mkdir()
        marker = target / "marker.txt"
        marker.write_text("keep", encoding="utf-8")
        notes = self.project_path(slug) / projects.NOTES_DIR
        notes.mkdir()
        self.symlink_or_skip(target, notes / "bible")
        projects.delete_project(self.workspace, slug)
        self.assertFalse(self.project_path(slug).exists())
        trashed = list((self.workspace / projects.TRASH_DIR).iterdir())
        self.assertEqual(len(trashed), 1)
        self.assertTrue((trashed[0] / projects.NOTES_DIR / "bible").is_symlink())
        self.assertEqual(marker.read_text(encoding="utf-8"), "keep")

    def test_delete_with_symlinked_trash_rejected(self):
        project = self.create()
        slug = project["slug"]
        target = self.outside / "trash-target"
        target.mkdir()
        self.symlink_or_skip(target, self.workspace / projects.TRASH_DIR)
        with self.assertRaises(projects.ProjectError):
            projects.delete_project(self.workspace, slug)
        self.assertTrue(
            (self.project_path(slug) / projects.SCRIPT_FILE).is_file())
        self.assertEqual(list(target.iterdir()), [])

    def test_delete_race_symlink_does_not_delete_target(self):
        project = self.create()
        slug = project["slug"]
        target = self.outside / "delete-target"
        target.mkdir()
        marker = target / "marker.txt"
        marker.write_text("keep", encoding="utf-8")
        moved = self.outside / "original-project"
        original_move = projects._Dir.move_entry_no_replace

        def swapping_move(self_dir, src_name, dest_dir, dest_name):
            os.rename(str(self.project_path(slug)), str(moved))
            self.symlink_or_skip(target, self.project_path(slug))
            return original_move(self_dir, src_name, dest_dir, dest_name)

        raised = False
        with mock.patch.object(projects._Dir, "move_entry_no_replace",
                               swapping_move):
            try:
                projects.delete_project(self.workspace, slug)
            except projects.ProjectError:
                raised = True
        self.assertEqual(marker.read_text(encoding="utf-8"), "keep")
        self.assertTrue(target.is_dir())
        if not raised:
            trashed = list((self.workspace / projects.TRASH_DIR).iterdir())
            self.assertEqual(len(trashed), 1)
            self.assertTrue(trashed[0].is_symlink())

    # -- descriptor-anchored TOCTOU behavior ------------------------------

    @unittest.skipUnless(projects._HAS_DIR_FD,
                         "descriptor-relative operations unavailable")
    def test_note_write_survives_category_directory_swap(self):
        project = self.create()
        slug = project["slug"]
        projects.save_note(self.workspace, slug, "bible", "overview", "Before.\n")
        category = self.project_path(slug) / projects.NOTES_DIR / "bible"
        moved = self.project_path(slug) / projects.NOTES_DIR / "bible-real"
        target = self.outside / "outside-bible"
        target.mkdir()
        marker = target / "overview.md"
        marker.write_text("OUTSIDE\n", encoding="utf-8")
        original_write = projects._Dir.write_atomic
        swapped = {"done": False}

        def swapping_write(self_dir, name, text):
            if not swapped["done"]:
                swapped["done"] = True
                os.rename(str(category), str(moved))
                self.symlink_or_skip(target, category)
            return original_write(self_dir, name, text)

        with mock.patch.object(projects._Dir, "write_atomic", swapping_write):
            result = projects.save_note(
                self.workspace, slug, "bible", "overview", "After.\n")
        self.assertTrue(result["saved"])
        self.assertEqual(marker.read_text(encoding="utf-8"), "OUTSIDE\n")
        self.assertEqual(
            (moved / "overview.md").read_text(encoding="utf-8"), "After.\n")

    @unittest.skipUnless(projects._HAS_DIR_FD,
                         "descriptor-relative operations unavailable")
    def test_script_write_survives_project_directory_swap(self):
        project = self.create()
        slug = project["slug"]
        moved = self.outside / "real-project"
        fake = self.outside / "fake-project"
        fake.mkdir()
        fake_script = fake / projects.SCRIPT_FILE
        fake_script.write_text("FAKE\n", encoding="utf-8")
        original_write = projects._Dir.write_atomic
        swapped = {"done": False}

        def swapping_write(self_dir, name, text):
            if name == projects.SCRIPT_FILE and not swapped["done"]:
                swapped["done"] = True
                os.rename(str(self.project_path(slug)), str(moved))
                self.symlink_or_skip(fake, self.project_path(slug))
            return original_write(self_dir, name, text)

        with mock.patch.object(projects._Dir, "write_atomic", swapping_write):
            result = projects.save_script(self.workspace, slug, "New.\n")
        self.assertTrue(result["saved"])
        self.assertEqual(fake_script.read_text(encoding="utf-8"), "FAKE\n")
        self.assertEqual(
            (moved / projects.SCRIPT_FILE).read_text(encoding="utf-8"),
            "New.\n")

if __name__ == "__main__":
    unittest.main()

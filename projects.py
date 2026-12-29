"""Project storage for lerqio.

A workspace is a directory (default ~/.lerqio) containing one folder per
project. Each project folder holds:

    project.json       metadata (title, author, draft_date, contact, ...)
    script.fountain    the screenplay source
    history/           timestamped snapshots of script.fountain (max 50)
    notes/             free-form notes, one folder per category:
                       bible/, characters/, world/, research/

Deleted projects are moved to <workspace>/trash/<slug>-<timestamp>/ rather
than removed. All disk access goes through this module. Paths are validated so
a project slug can never escape the workspace.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

PROJECT_FILE = "project.json"
SCRIPT_FILE = "script.fountain"
HISTORY_DIR = "history"
TRASH_DIR = "trash"
RESERVED_SLUGS = {TRASH_DIR}
NOTES_DIR = "notes"
NOTE_CATEGORIES = ("bible", "characters", "world", "research")
NOTE_SUFFIX = ".md"
DEFAULT_NOTE = "overview"
MAX_SNAPSHOTS = 50
MAX_SCRIPT_BYTES = 5 * 1024 * 1024
MAX_NOTE_BYTES = 256 * 1024
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
DEFAULT_WORKSPACE = Path.home() / ".lerqio"


class ProjectError(Exception):
    """Raised for invalid project operations (bad slug, missing project)."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug[:64] or "untitled"


def validate_slug(slug: str) -> str:
    if not SLUG_RE.match(slug or ""):
        raise ProjectError("Invalid project name: %r" % slug, 400)
    return slug


def workspace_root(workspace: Optional[str] = None) -> Path:
    root = Path(workspace).expanduser() if workspace else DEFAULT_WORKSPACE
    root = root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def project_dir(root: Path, slug: str) -> Path:
    validate_slug(slug)
    path = (root / slug).resolve()
    if path.parent != root:
        raise ProjectError("Invalid project path", 400)
    return path


def _read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write_atomic(path: Path, text: str) -> None:
    """Write text to a temp file in the same directory, then replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def list_projects(root: Path) -> List[dict]:
    projects = []
    for child in sorted(root.iterdir(), key=lambda p: p.name.lower()):
        if not child.is_dir() or not SLUG_RE.match(child.name):
            continue
        script = child / SCRIPT_FILE
        if not script.exists():
            continue
        meta = _read_json(child / PROJECT_FILE)
        stat = script.stat()
        projects.append({
            "slug": child.name,
            "title": meta.get("title") or child.name,
            "author": meta.get("author", ""),
            "updated": datetime.fromtimestamp(
                stat.st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "size": stat.st_size,
        })
    projects.sort(key=lambda p: p["updated"], reverse=True)
    return projects


def create_project(root: Path, title: str, author: str = "") -> dict:
    title = (title or "").strip()
    if not title:
        raise ProjectError("Title is required", 400)
    if len(title) > 200:
        raise ProjectError("Title is too long", 400)
    base = slugify(title)
    slug = base
    counter = 2
    while slug in RESERVED_SLUGS or (root / slug).exists():
        slug = "%s-%d" % (base, counter)
        counter += 1
    folder = root / slug
    folder.mkdir(parents=True)
    (folder / HISTORY_DIR).mkdir()
    meta = {
        "title": title,
        "author": (author or "").strip()[:200],
        "draft_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "contact": "",
        "target_minutes": 0,
        "created": _now(),
        "updated": _now(),
    }
    _write_atomic(folder / PROJECT_FILE, json.dumps(meta, indent=2) + "\n")
    initial = (
        "Title: %s\nAuthor: %s\nDraft date: %s\n\n"
        "FADE IN:\n\n"
        "INT. LOCATION - DAY\n\n"
        "Action.\n"
    ) % (title, meta["author"], meta["draft_date"])
    _write_atomic(folder / SCRIPT_FILE, initial)
    return load_project(root, slug)


def load_project(root: Path, slug: str) -> dict:
    folder = project_dir(root, slug)
    script_path = folder / SCRIPT_FILE
    if not script_path.exists():
        raise ProjectError("Project not found: %s" % slug, 404)
    meta = _read_json(folder / PROJECT_FILE)
    return {
        "slug": slug,
        "title": meta.get("title") or slug,
        "author": meta.get("author", ""),
        "draft_date": meta.get("draft_date", ""),
        "contact": meta.get("contact", ""),
        "target_minutes": meta.get("target_minutes", 0),
        "updated": meta.get("updated", ""),
        "script": script_path.read_text(encoding="utf-8"),
        "history": list_history(root, slug),
    }


def save_script(root: Path, slug: str, text: str,
                snapshot: bool = True) -> dict:
    if not isinstance(text, str):
        raise ProjectError("Script must be text", 400)
    if len(text.encode("utf-8")) > MAX_SCRIPT_BYTES:
        raise ProjectError("Script is too large", 413)
    folder = project_dir(root, slug)
    if not (folder / SCRIPT_FILE).exists():
        raise ProjectError("Project not found: %s" % slug, 404)

    old = (folder / SCRIPT_FILE).read_text(encoding="utf-8")
    if old == text:
        return {"saved": False, "updated": _read_json(folder / PROJECT_FILE).get("updated", "")}

    if snapshot:
        _snapshot(folder, old)
    _write_atomic(folder / SCRIPT_FILE, text)
    meta = _read_json(folder / PROJECT_FILE)
    meta["updated"] = _now()
    _write_atomic(folder / PROJECT_FILE, json.dumps(meta, indent=2) + "\n")
    return {"saved": True, "updated": meta["updated"]}


def update_meta(root: Path, slug: str, changes: Dict) -> dict:
    folder = project_dir(root, slug)
    if not (folder / PROJECT_FILE).exists():
        raise ProjectError("Project not found: %s" % slug, 404)
    meta = _read_json(folder / PROJECT_FILE)
    allowed = {"title", "author", "draft_date", "contact", "target_minutes"}
    for key, value in changes.items():
        if key not in allowed:
            continue
        if key == "target_minutes":
            try:
                value = max(0, int(value))
            except (TypeError, ValueError):
                raise ProjectError("target_minutes must be a number", 400)
        elif key == "title":
            value = str(value or "").strip()
            if not value:
                raise ProjectError("Title is required", 400)
            if len(value) > 200:
                raise ProjectError("Title is too long", 400)
        else:
            value = str(value)[:500]
        meta[key] = value
    meta["updated"] = _now()
    _write_atomic(folder / PROJECT_FILE, json.dumps(meta, indent=2) + "\n")
    return meta


def delete_project(root: Path, slug: str) -> None:
    """Move a project folder to trash/ so a mistaken delete is recoverable."""
    folder = project_dir(root, slug)
    if not folder.exists():
        raise ProjectError("Project not found: %s" % slug, 404)
    trash = root / TRASH_DIR
    trash.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")[:-3]
    target = trash / ("%s-%s" % (slug, stamp))
    counter = 1
    while target.exists():
        target = trash / ("%s-%s-%d" % (slug, stamp, counter))
        counter += 1
    shutil.move(str(folder), str(target))


# ---------------------------------------------------------------------------
# Notes
# ---------------------------------------------------------------------------

def _notes_root(root: Path, slug: str) -> Path:
    folder = project_dir(root, slug)
    if not (folder / SCRIPT_FILE).exists():
        raise ProjectError("Project not found: %s" % slug, 404)
    notes = folder / NOTES_DIR
    if notes.resolve() != notes:
        raise ProjectError("Unsafe notes directory", 400)
    if notes.exists() and not notes.is_dir():
        raise ProjectError("Notes path is not a directory", 400)
    return notes


def _note_category_dir(root: Path, slug: str, category: str) -> Path:
    if category not in NOTE_CATEGORIES:
        raise ProjectError("Unknown note category: %r" % category, 400)
    base = _notes_root(root, slug) / category
    if base.resolve() != base:
        raise ProjectError("Unsafe note category: %r" % category, 400)
    if base.exists() and not base.is_dir():
        raise ProjectError("Note category is not a directory: %r" % category, 400)
    return base


def _note_path(root: Path, slug: str, category: str, entry: str) -> Path:
    """Resolve notes/<category>/<entry>.md, rejecting anything outside it."""
    if not SLUG_RE.match(entry or ""):
        raise ProjectError("Invalid note name: %r" % entry, 400)
    base = _note_category_dir(root, slug, category)
    path = base / (entry + NOTE_SUFFIX)
    if path.resolve() != path or path.parent != base:
        raise ProjectError("Invalid note path", 400)
    if path.exists() and not path.is_file():
        raise ProjectError("Note path is not a file", 400)
    return path


def _note_entry(path: Path) -> dict:
    stat = path.stat()
    return {
        "name": path.stem,
        "size": stat.st_size,
        "updated": datetime.fromtimestamp(
            stat.st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def list_notes(root: Path, slug: str) -> List[dict]:
    notes = _notes_root(root, slug)
    categories = []
    for category in NOTE_CATEGORIES:
        entries = []
        base = _note_category_dir(root, slug, category)
        if base.is_dir():
            for path in sorted(base.iterdir(), key=lambda p: p.name.lower()):
                if path.suffix != NOTE_SUFFIX:
                    continue
                if not SLUG_RE.match(path.stem):
                    continue
                try:
                    checked = _note_path(root, slug, category, path.stem)
                except ProjectError:
                    continue
                if not checked.is_file():
                    continue
                entries.append(_note_entry(checked))
        if not any(item["name"] == DEFAULT_NOTE for item in entries):
            entries.insert(0, {"name": DEFAULT_NOTE, "size": 0, "updated": ""})
        categories.append({"name": category, "entries": entries})
    return categories


def read_note(root: Path, slug: str, category: str, entry: str) -> str:
    path = _note_path(root, slug, category, entry)
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8")


def save_note(root: Path, slug: str, category: str, entry: str,
              text: str) -> dict:
    if not isinstance(text, str):
        raise ProjectError("Note must be text", 400)
    if len(text.encode("utf-8")) > MAX_NOTE_BYTES:
        raise ProjectError("Note is too large", 413)
    path = _note_path(root, slug, category, entry)
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return {"saved": False, "updated": _note_entry(path)["updated"]}
    _write_atomic(path, text)
    return {"saved": True, "updated": _note_entry(path)["updated"]}


# ---------------------------------------------------------------------------
# History snapshots
# ---------------------------------------------------------------------------

SNAPSHOT_RE = re.compile(r"^(\d{8}-\d{6}-\d{3})(?:-\d+)?\.fountain$")


def _snapshot(folder: Path, text: str) -> Optional[str]:
    history = folder / HISTORY_DIR
    history.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")[:-3]
    snapshot_id = stamp
    counter = 1
    while (history / ("%s.fountain" % snapshot_id)).exists():
        snapshot_id = "%s-%d" % (stamp, counter)
        counter += 1
    _write_atomic(history / ("%s.fountain" % snapshot_id), text)
    snapshots = sorted(history.iterdir(), key=lambda p: p.name)
    while len(snapshots) > MAX_SNAPSHOTS:
        snapshots.pop(0).unlink(missing_ok=True)
    return snapshot_id


def list_history(root: Path, slug: str) -> List[dict]:
    folder = project_dir(root, slug)
    history = folder / HISTORY_DIR
    if not history.is_dir():
        return []
    items = []
    for path in sorted(history.iterdir(), key=lambda p: p.name, reverse=True):
        if not SNAPSHOT_RE.match(path.name):
            continue
        stat = path.stat()
        items.append({
            "id": path.stem,
            "size": stat.st_size,
            "created": datetime.fromtimestamp(
                stat.st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        })
    return items


def read_snapshot(root: Path, slug: str, snapshot_id: str) -> str:
    if not SNAPSHOT_RE.match(snapshot_id + ".fountain"):
        raise ProjectError("Invalid snapshot id", 400)
    path = project_dir(root, slug) / HISTORY_DIR / ("%s.fountain" % snapshot_id)
    if not path.exists():
        raise ProjectError("Snapshot not found", 404)
    return path.read_text(encoding="utf-8")


def restore_snapshot(root: Path, slug: str, snapshot_id: str) -> dict:
    text = read_snapshot(root, slug, snapshot_id)
    return save_script(root, slug, text, snapshot=True)

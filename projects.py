"""Project storage for lerqio.

A workspace is a directory (default ~/.lerqio) containing one folder per
project. Each project folder holds:

    project.json       metadata (title, author, draft_date, contact, ...)
    script.fountain    the screenplay source
    history/           timestamped snapshots of script.fountain (max 50)
    notes/             free-form notes, one folder per category:
                       bible/, characters/, world/, research/

Deleted projects are moved to <workspace>/trash/<slug>-<timestamp>/ rather
than removed. All disk access goes through this module.

On POSIX platforms with ``dir_fd`` support, workspace operations are performed
through directory file descriptors with ``O_NOFOLLOW``/``O_DIRECTORY``. This
prevents symlink swaps between validation and I/O. Platforms without those
primitives fall back to lstat validation and fail closed for known-unsafe
entries; see DESIGN.md for the portable fallback's TOCTOU limitation.
"""

from __future__ import annotations

import difflib
import errno
import json
import os
import re
import secrets
import stat
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

PROJECT_FILE = "project.json"
SCRIPT_FILE = "script.fountain"
HISTORY_DIR = "history"
TRASH_DIR = "trash"
RESERVED_SLUGS = {TRASH_DIR}
NOTES_DIR = "notes"
NOTE_CATEGORIES = ("bible", "characters", "world", "research")
NOTE_SUFFIX = ".md"
SNAPSHOT_SUFFIX = ".fountain"
DEFAULT_NOTE = "overview"
MAX_SNAPSHOTS = 50
MAX_SCRIPT_BYTES = 5 * 1024 * 1024
MAX_NOTE_BYTES = 256 * 1024
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
DEFAULT_WORKSPACE = Path.home() / ".lerqio"

_O_CLOEXEC = getattr(os, "O_CLOEXEC", 0)
_O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_O_DIRECTORY = getattr(os, "O_DIRECTORY", 0)
_O_NONBLOCK = getattr(os, "O_NONBLOCK", 0)
_O_BINARY = getattr(os, "O_BINARY", 0)

# Descriptor-relative operations are the security boundary on POSIX. Require
# every primitive used below before enabling this path.
_HAS_DIR_FD = (
    hasattr(os, "supports_dir_fd")
    and hasattr(os, "supports_fd")
    and os.open in os.supports_dir_fd
    and os.stat in os.supports_dir_fd
    and os.unlink in os.supports_dir_fd
    and os.mkdir in os.supports_dir_fd
    and os.rename in os.supports_dir_fd
    and os.listdir in os.supports_fd
    and bool(_O_NOFOLLOW)
    and bool(_O_DIRECTORY)
)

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
    try:
        info = os.stat(str(root), follow_symlinks=False)
    except OSError:
        raise ProjectError("Unsafe workspace directory", 400)
    if not stat.S_ISDIR(info.st_mode):
        raise ProjectError("Unsafe workspace directory", 400)
    return root

def project_dir(root: Path, slug: str) -> Path:
    """Return a validated project path.

    This helper is kept for callers that need a Path. Storage operations use
    descriptor-relative I/O instead of validating this path and then reopening
    it by name.
    """
    validate_slug(slug)
    root_path = Path(root)
    candidate = root_path / slug
    try:
        info = os.stat(str(candidate), follow_symlinks=False)
    except FileNotFoundError:
        info = None
    if info is not None and not stat.S_ISDIR(info.st_mode):
        raise ProjectError("Invalid project path", 400)
    resolved_root = root_path.resolve()
    resolved = candidate.resolve()
    if resolved.parent != resolved_root:
        raise ProjectError("Invalid project path", 400)
    return resolved

def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def _format_mtime(value: float) -> str:
    return datetime.fromtimestamp(
        value, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def _unsafe(message: str) -> ProjectError:
    return ProjectError(message, 400)

class _Dir:
    """Directory handle for boundary-enforced workspace operations.

    On POSIX the handle owns a directory fd and every operation is relative to
    that fd. Without dir_fd support it owns a Path and validates entries with
    lstat before each operation (documented portable fallback).
    """

    def __init__(self, fd: Optional[int] = None, path: Optional[Path] = None):
        self.fd = fd
        self.path = path

    def __enter__(self) -> "_Dir":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def close(self) -> None:
        if self.fd is not None:
            fd = self.fd
            self.fd = None
            os.close(fd)

    def _child(self, name: str) -> Path:
        return self.path / name

    def lstat(self, name: str):
        if self.fd is not None:
            try:
                return os.stat(name, dir_fd=self.fd, follow_symlinks=False)
            except FileNotFoundError:
                return None
            except OSError as exc:
                raise _unsafe("Unsafe path entry: %s" % name) from exc
        try:
            return os.stat(str(self._child(name)), follow_symlinks=False)
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise _unsafe("Unsafe path entry: %s" % name) from exc

    def list_names(self) -> List[str]:
        if self.fd is not None:
            try:
                return os.listdir(self.fd)
            except OSError as exc:
                raise _unsafe("Cannot list directory") from exc
        try:
            return os.listdir(str(self.path))
        except OSError as exc:
            raise _unsafe("Cannot list directory") from exc

    def open_subdir(self, name: str, create: bool = False) -> Optional["_Dir"]:
        if self.fd is not None:
            if create:
                try:
                    os.mkdir(name, 0o777, dir_fd=self.fd)
                except FileExistsError:
                    pass
                except OSError as exc:
                    raise _unsafe("Cannot create directory: %s" % name) from exc
            flags = os.O_RDONLY | _O_DIRECTORY | _O_NOFOLLOW | _O_CLOEXEC
            try:
                fd = os.open(name, flags, dir_fd=self.fd)
            except FileNotFoundError:
                if create:
                    raise _unsafe("Directory disappeared: %s" % name)
                return None
            except OSError as exc:
                if exc.errno in (errno.ELOOP, errno.ENOTDIR, errno.EISDIR):
                    raise _unsafe("Unsafe directory entry: %s" % name) from exc
                if exc.errno == errno.ENOENT:
                    if create:
                        raise _unsafe("Directory disappeared: %s" % name)
                    return None
                raise _unsafe("Cannot open directory: %s" % name) from exc
            return _Dir(fd=fd)

        child = self._child(name)
        if create:
            try:
                child.mkdir(mode=0o777)
            except FileExistsError:
                pass
            except OSError as exc:
                raise _unsafe("Cannot create directory: %s" % name) from exc
        try:
            info = os.stat(str(child), follow_symlinks=False)
        except FileNotFoundError:
            if create:
                raise _unsafe("Directory disappeared: %s" % name)
            return None
        except OSError as exc:
            raise _unsafe("Unsafe directory entry: %s" % name) from exc
        if not stat.S_ISDIR(info.st_mode):
            raise _unsafe("Unsafe directory entry: %s" % name)
        return _Dir(path=child)

    def mkdir_exclusive(self, name: str) -> None:
        if self.fd is not None:
            try:
                os.mkdir(name, 0o777, dir_fd=self.fd)
            except FileExistsError:
                raise
            except OSError as exc:
                raise _unsafe("Cannot create directory: %s" % name) from exc
            return
        try:
            self._child(name).mkdir(mode=0o777)
        except FileExistsError:
            raise
        except OSError as exc:
            raise _unsafe("Cannot create directory: %s" % name) from exc

    def stat_regular(self, name: str):
        info = self.lstat(name)
        if info is None:
            return None
        if not stat.S_ISREG(info.st_mode):
            raise _unsafe("Not a regular file: %s" % name)
        return info

    def read_regular(self, name: str,
                     preserve_newlines: bool = False) -> Optional[str]:
        info = self.stat_regular(name)
        if info is None:
            return None
        flags = os.O_RDONLY | _O_NOFOLLOW | _O_NONBLOCK | _O_CLOEXEC | _O_BINARY
        if self.fd is not None:
            try:
                fd = os.open(name, flags, dir_fd=self.fd)
            except FileNotFoundError:
                return None
            except OSError as exc:
                if exc.errno in (
                        errno.ELOOP, errno.ENOTDIR, errno.EISDIR, errno.ENXIO):
                    raise _unsafe("Unsafe file: %s" % name) from exc
                raise _unsafe("Cannot open file: %s" % name) from exc
        else:
            try:
                fd = os.open(str(self._child(name)), flags)
            except FileNotFoundError:
                return None
            except OSError as exc:
                if exc.errno in (
                        errno.ELOOP, errno.ENOTDIR, errno.EISDIR, errno.ENXIO):
                    raise _unsafe("Unsafe file: %s" % name) from exc
                raise _unsafe("Cannot open file: %s" % name) from exc
        handle = None
        try:
            opened = os.fstat(fd)
            if not stat.S_ISREG(opened.st_mode):
                raise _unsafe("Not a regular file: %s" % name)
            handle = os.fdopen(
                fd, "r", encoding="utf-8",
                newline="" if preserve_newlines else None)
            fd = None
            return handle.read()
        finally:
            if handle is not None:
                handle.close()
            elif fd is not None:
                os.close(fd)

    def write_atomic(self, name: str, text: str):
        self.stat_regular(name)
        if self.fd is not None:
            tmp = None
            fd = None
            try:
                for _ in range(100):
                    candidate = ".tmp-" + secrets.token_hex(12)
                    flags = (
                        os.O_WRONLY | os.O_CREAT | os.O_EXCL | _O_NOFOLLOW
                        | _O_CLOEXEC | _O_BINARY
                    )
                    try:
                        fd = os.open(
                            candidate, flags, 0o600, dir_fd=self.fd)
                        tmp = candidate
                        break
                    except FileExistsError:
                        continue
                if tmp is None:
                    raise _unsafe("Cannot create temporary file")
                handle = os.fdopen(
                    fd, "w", encoding="utf-8", newline="")
                fd = None
                with handle:
                    handle.write(text)
                    info = os.fstat(handle.fileno())
                # Re-check immediately before the atomic rename. A swap after
                # this point can only replace the directory entry, not write
                # through a symlink outside the directory.
                self.stat_regular(name)
                os.rename(tmp, name, src_dir_fd=self.fd, dst_dir_fd=self.fd)
                tmp = None
                return info
            except ProjectError:
                raise
            except OSError as exc:
                raise _unsafe("Cannot write file: %s" % name) from exc
            finally:
                if fd is not None:
                    os.close(fd)
                if tmp is not None:
                    try:
                        os.unlink(tmp, dir_fd=self.fd)
                    except OSError:
                        pass

        tmp_path = None
        fd = None
        try:
            for _ in range(100):
                candidate = self._child(".tmp-" + secrets.token_hex(12))
                flags = (
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL | _O_NOFOLLOW
                    | _O_CLOEXEC | _O_BINARY
                )
                try:
                    fd = os.open(str(candidate), flags, 0o600)
                    tmp_path = candidate
                    break
                except FileExistsError:
                    continue
            if tmp_path is None:
                raise _unsafe("Cannot create temporary file")
            handle = os.fdopen(fd, "w", encoding="utf-8", newline="")
            fd = None
            with handle:
                handle.write(text)
                info = os.fstat(handle.fileno())
            self.stat_regular(name)
            os.replace(str(tmp_path), str(self._child(name)))
            tmp_path = None
            return info
        except ProjectError:
            raise
        except OSError as exc:
            raise _unsafe("Cannot write file: %s" % name) from exc
        finally:
            if fd is not None:
                os.close(fd)
            if tmp_path is not None:
                try:
                    os.unlink(str(tmp_path))
                except OSError:
                    pass

    def create_exclusive(self, name: str, text: str):
        flags = (
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | _O_NOFOLLOW
            | _O_CLOEXEC | _O_BINARY
        )
        fd = None
        created = False
        complete = False
        try:
            if self.fd is not None:
                fd = os.open(name, flags, 0o600, dir_fd=self.fd)
            else:
                fd = os.open(str(self._child(name)), flags, 0o600)
            created = True
            handle = os.fdopen(fd, "w", encoding="utf-8", newline="")
            fd = None
            with handle:
                handle.write(text)
                info = os.fstat(handle.fileno())
            complete = True
            return info
        except FileExistsError:
            raise
        except ProjectError:
            raise
        except OSError as exc:
            raise _unsafe("Cannot write file: %s" % name) from exc
        finally:
            if fd is not None:
                os.close(fd)
            if created and not complete:
                try:
                    self.unlink(name)
                except ProjectError:
                    pass

    def unlink(self, name: str, missing_ok: bool = True) -> None:
        try:
            if self.fd is not None:
                os.unlink(name, dir_fd=self.fd)
            else:
                os.unlink(str(self._child(name)))
        except FileNotFoundError:
            if not missing_ok:
                raise
        except OSError as exc:
            raise _unsafe("Cannot remove file: %s" % name) from exc

    def move_entry_no_replace(self, src_name: str, dest_dir: "_Dir",
                              dest_name: str) -> None:
        if self.fd is not None and dest_dir.fd is not None:
            # Reserve the destination name exclusively. POSIX rename can then
            # replace only that empty placeholder, never an existing trashed
            # project. If the source entry was swapped for a non-directory,
            # rename fails and the placeholder is removed.
            os.mkdir(dest_name, 0o777, dir_fd=dest_dir.fd)
            try:
                os.rename(
                    src_name, dest_name,
                    src_dir_fd=self.fd, dst_dir_fd=dest_dir.fd)
            except OSError:
                try:
                    os.rmdir(dest_name, dir_fd=dest_dir.fd)
                except OSError:
                    pass
                raise
            return
        dest_path = dest_dir._child(dest_name)
        if os.path.lexists(str(dest_path)):
            raise FileExistsError(errno.EEXIST, "File exists", str(dest_path))
        os.rename(str(self._child(src_name)), str(dest_path))

def _open_root(root: Path) -> _Dir:
    path = Path(root)
    if _HAS_DIR_FD:
        flags = os.O_RDONLY | _O_DIRECTORY | _O_NOFOLLOW | _O_CLOEXEC
        try:
            fd = os.open(str(path), flags)
        except FileNotFoundError as exc:
            raise ProjectError("Workspace not found", 404) from exc
        except OSError as exc:
            if exc.errno in (errno.ELOOP, errno.ENOTDIR, errno.EISDIR):
                raise _unsafe("Unsafe workspace directory") from exc
            raise _unsafe("Cannot open workspace directory") from exc
        return _Dir(fd=fd)
    try:
        info = os.stat(str(path), follow_symlinks=False)
    except FileNotFoundError as exc:
        raise ProjectError("Workspace not found", 404) from exc
    except OSError as exc:
        raise _unsafe("Unsafe workspace directory") from exc
    if not stat.S_ISDIR(info.st_mode):
        raise _unsafe("Unsafe workspace directory")
    return _Dir(path=path)

def _open_project(root: Path, slug: str) -> _Dir:
    validate_slug(slug)
    with _open_root(root) as root_dir:
        project = root_dir.open_subdir(slug)
    if project is None:
        raise ProjectError("Project not found: %s" % slug, 404)
    return project

def _read_project_meta(project: _Dir, slug: str,
                       required: bool = False) -> dict:
    try:
        raw = project.read_regular(PROJECT_FILE)
    except ProjectError as exc:
        raise _unsafe("Unsafe project metadata") from exc
    if raw is None:
        if required:
            raise ProjectError("Project not found: %s" % slug, 404)
        return {}
    try:
        data = json.loads(raw)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}

def _write_project_meta(project: _Dir, meta: dict) -> None:
    try:
        project.write_atomic(PROJECT_FILE, json.dumps(meta, indent=2) + "\n")
    except ProjectError as exc:
        raise _unsafe("Unsafe project metadata") from exc

def _read_script(project: _Dir, slug: str) -> str:
    try:
        text = project.read_regular(SCRIPT_FILE, preserve_newlines=True)
    except ProjectError as exc:
        raise _unsafe("Unsafe screenplay file") from exc
    if text is None:
        raise ProjectError("Project not found: %s" % slug, 404)
    return text

def _require_project_script(project: _Dir, slug: str) -> None:
    info = project.lstat(SCRIPT_FILE)
    if info is None:
        raise ProjectError("Project not found: %s" % slug, 404)
    if not stat.S_ISREG(info.st_mode):
        raise _unsafe("Unsafe screenplay file")

def _list_history_dir(project: _Dir) -> List[dict]:
    history = project.open_subdir(HISTORY_DIR)
    if history is None:
        return []
    with history:
        items = []
        for name in sorted(history.list_names(), reverse=True):
            if not SNAPSHOT_RE.match(name):
                continue
            info = history.lstat(name)
            if info is None or not stat.S_ISREG(info.st_mode):
                continue
            items.append({
                "id": name[:-len(SNAPSHOT_SUFFIX)],
                "size": info.st_size,
                "created": _format_mtime(info.st_mtime),
            })
        return items

def _load_project_dir(project: _Dir, slug: str) -> dict:
    script = _read_script(project, slug)
    meta = _read_project_meta(project, slug)
    return {
        "slug": slug,
        "title": meta.get("title") or slug,
        "author": meta.get("author", ""),
        "draft_date": meta.get("draft_date", ""),
        "contact": meta.get("contact", ""),
        "target_minutes": meta.get("target_minutes", 0),
        "updated": meta.get("updated", ""),
        "script": script,
        "history": _list_history_dir(project),
    }

def list_projects(root: Path) -> List[dict]:
    projects = []
    with _open_root(root) as root_dir:
        for name in sorted(root_dir.list_names(), key=str.lower):
            if name in RESERVED_SLUGS or not SLUG_RE.match(name):
                continue
            try:
                info = root_dir.lstat(name)
                if info is None or not stat.S_ISDIR(info.st_mode):
                    continue
                project = root_dir.open_subdir(name)
                if project is None:
                    continue
                with project:
                    script = project.stat_regular(SCRIPT_FILE)
                    if script is None:
                        continue
                    meta = _read_project_meta(project, name)
                    projects.append({
                        "slug": name,
                        "title": meta.get("title") or name,
                        "author": meta.get("author", ""),
                        "updated": _format_mtime(script.st_mtime),
                        "size": script.st_size,
                    })
            except ProjectError:
                continue
    projects.sort(key=lambda p: p["updated"], reverse=True)
    return projects

def create_project(root: Path, title: str, author: str = "") -> dict:
    title = (title or "").strip()
    if not title:
        raise ProjectError("Title is required", 400)
    if len(title) > 200:
        raise ProjectError("Title is too long", 400)
    base = slugify(title)
    with _open_root(root) as root_dir:
        slug = base
        counter = 2
        while True:
            if slug not in RESERVED_SLUGS:
                try:
                    root_dir.mkdir_exclusive(slug)
                    break
                except FileExistsError:
                    pass
            slug = "%s-%d" % (base, counter)
            counter += 1
        project = root_dir.open_subdir(slug)
        if project is None:
            raise ProjectError("Could not create project", 400)
        with project:
            history = project.open_subdir(HISTORY_DIR, create=True)
            if history is None:
                raise ProjectError("Could not create project history", 400)
            history.close()
            meta = {
                "title": title,
                "author": (author or "").strip()[:200],
                "draft_date": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                "contact": "",
                "target_minutes": 0,
                "created": _now(),
                "updated": _now(),
            }
            _write_project_meta(project, meta)
            initial = (
                "Title: %s\nAuthor: %s\nDraft date: %s\n\n"
                "FADE IN:\n\n"
                "INT. LOCATION - DAY\n\n"
                "Action.\n"
            ) % (title, meta["author"], meta["draft_date"])
            try:
                project.write_atomic(SCRIPT_FILE, initial)
            except ProjectError as exc:
                raise _unsafe("Unsafe screenplay file") from exc
            return _load_project_dir(project, slug)

def load_project(root: Path, slug: str) -> dict:
    with _open_project(root, slug) as project:
        return _load_project_dir(project, slug)

_LINE_SPLIT = re.compile(r"\r\n|\r|\n")

def _split_line_parts(text: str) -> List[Tuple[str, str]]:
    parts = []
    start = 0
    for match in _LINE_SPLIT.finditer(text):
        parts.append((text[start:match.start()], match.group()))
        start = match.end()
    if start < len(text):
        parts.append((text[start:], ""))
    return parts

def _preserve_line_endings(old: str, text: str) -> str:
    """Re-apply a stored file's per-line endings to LF-normalized text.

    Browsers submit textarea content with LF endings. Line contents are
    diffed against the stored file so unchanged lines keep their original
    ending, including in mixed-ending files. Inserted or replaced lines take
    the ending of the original line before them (the first line is used at
    the start of the file, with "\n" as the last resort). A submission that
    already carries CR characters is treated as authoritative and returned
    unchanged. A submission with no line-ending change and no textual change
    reconciles back to the stored text, so save_script reports no change.
    """
    if "\r" not in old or "\r" in text:
        return text
    old_parts = _split_line_parts(old)
    if not old_parts:
        return text
    old_lines = [line for line, _ in old_parts]
    endings = [end for _, end in old_parts]
    trailing = next((end for end in reversed(endings) if end), "\n")
    new_parts = _split_line_parts(text)
    new_lines = [line for line, _ in new_parts]
    matcher = difflib.SequenceMatcher(None, old_lines, new_lines,
                                      autojunk=False)
    pairs = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            for offset in range(j2 - j1):
                pairs.append((new_lines[j1 + offset], endings[i1 + offset]))
            continue
        if j1 == j2:
            continue
        ending = endings[i1 - 1] if i1 > 0 else endings[0]
        for line in new_lines[j1:j2]:
            pairs.append((line, ending))
    if pairs:
        line, ending = pairs[-1]
        if text.endswith(("\n", "\r")):
            pairs[-1] = (line, ending or trailing)
        else:
            pairs[-1] = (line, "")
    return "".join(line + ending for line, ending in pairs)

def save_script(root: Path, slug: str, text: str,
                snapshot: bool = True) -> dict:
    if not isinstance(text, str):
        raise ProjectError("Script must be text", 400)
    if len(text.encode("utf-8")) > MAX_SCRIPT_BYTES:
        raise ProjectError("Script is too large", 413)
    with _open_project(root, slug) as project:
        old = _read_script(project, slug)
        meta = _read_project_meta(project, slug)
        if old != text:
            text = _preserve_line_endings(old, text)
            if len(text.encode("utf-8")) > MAX_SCRIPT_BYTES:
                raise ProjectError("Script is too large", 413)
        if old == text:
            return {"saved": False, "updated": meta.get("updated", "")}
        if snapshot:
            _snapshot(project, old)
        try:
            project.write_atomic(SCRIPT_FILE, text)
        except ProjectError as exc:
            raise _unsafe("Unsafe screenplay file") from exc
        meta["updated"] = _now()
        _write_project_meta(project, meta)
        return {"saved": True, "updated": meta["updated"]}

def update_meta(root: Path, slug: str, changes: Dict) -> dict:
    with _open_project(root, slug) as project:
        meta = _read_project_meta(project, slug, required=True)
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
        _write_project_meta(project, meta)
        return meta

def delete_project(root: Path, slug: str) -> None:
    """Move a project folder to trash/ so a mistaken delete is recoverable."""
    validate_slug(slug)
    with _open_root(root) as root_dir:
        project = root_dir.open_subdir(slug)
        if project is None:
            raise ProjectError("Project not found: %s" % slug, 404)
        try:
            trash = root_dir.open_subdir(TRASH_DIR, create=True)
            if trash is None:
                raise ProjectError("Could not open trash", 400)
            with trash:
                stamp = datetime.now(timezone.utc).strftime(
                    "%Y%m%d-%H%M%S-%f")[:-3]
                base = "%s-%s" % (slug, stamp)
                target = base
                counter = 1
                while True:
                    try:
                        root_dir.move_entry_no_replace(slug, trash, target)
                        break
                    except FileExistsError:
                        target = "%s-%d" % (base, counter)
                        counter += 1
                    except OSError as exc:
                        raise _unsafe("Unsafe project path") from exc
        finally:
            project.close()

# ---------------------------------------------------------------------------
# Notes
# ---------------------------------------------------------------------------

def _open_notes(root: Path, slug: str,
                create: bool = False) -> Optional[_Dir]:
    project = _open_project(root, slug)
    try:
        _require_project_script(project, slug)
        return project.open_subdir(NOTES_DIR, create=create)
    finally:
        project.close()

def _open_category(notes: Optional[_Dir], category: str,
                   create: bool = False) -> Optional[_Dir]:
    if category not in NOTE_CATEGORIES:
        raise ProjectError("Unknown note category: %r" % category, 400)
    if notes is None:
        if create:
            raise ProjectError("Notes directory unavailable", 400)
        return None
    return notes.open_subdir(category, create=create)

def _validate_note_entry(entry: str) -> str:
    if not SLUG_RE.match(entry or ""):
        raise ProjectError("Invalid note name: %r" % entry, 400)
    return entry

def _enter_optional(stack: ExitStack, directory: Optional[_Dir]):
    if directory is None:
        return None
    return stack.enter_context(directory)

def list_notes(root: Path, slug: str) -> List[dict]:
    with ExitStack() as stack:
        notes = _enter_optional(stack, _open_notes(root, slug))
        categories = []
        for category in NOTE_CATEGORIES:
            entries = []
            if notes is not None:
                base = _enter_optional(
                    stack, notes.open_subdir(category))
                if base is not None:
                    for name in sorted(
                            base.list_names(), key=lambda p: p.lower()):
                        if not name.endswith(NOTE_SUFFIX):
                            continue
                        stem = name[:-len(NOTE_SUFFIX)]
                        if not SLUG_RE.match(stem):
                            continue
                        info = base.lstat(name)
                        if info is None or not stat.S_ISREG(info.st_mode):
                            continue
                        entries.append({
                            "name": stem,
                            "size": info.st_size,
                            "updated": _format_mtime(info.st_mtime),
                        })
            if not any(item["name"] == DEFAULT_NOTE for item in entries):
                entries.insert(0, {
                    "name": DEFAULT_NOTE, "size": 0, "updated": ""})
            categories.append({"name": category, "entries": entries})
        return categories

def read_note(root: Path, slug: str, category: str, entry: str) -> str:
    _validate_note_entry(entry)
    if category not in NOTE_CATEGORIES:
        raise ProjectError("Unknown note category: %r" % category, 400)
    with ExitStack() as stack:
        notes = _enter_optional(stack, _open_notes(root, slug))
        if notes is None:
            return ""
        base = _enter_optional(
            stack, _open_category(notes, category))
        if base is None:
            return ""
        try:
            text = base.read_regular(entry + NOTE_SUFFIX)
        except ProjectError as exc:
            raise _unsafe("Unsafe note file") from exc
        return "" if text is None else text

def save_note(root: Path, slug: str, category: str, entry: str,
              text: str) -> dict:
    if not isinstance(text, str):
        raise ProjectError("Note must be text", 400)
    if len(text.encode("utf-8")) > MAX_NOTE_BYTES:
        raise ProjectError("Note is too large", 413)
    _validate_note_entry(entry)
    if category not in NOTE_CATEGORIES:
        raise ProjectError("Unknown note category: %r" % category, 400)
    with ExitStack() as stack:
        notes = _open_notes(root, slug, create=True)
        if notes is None:
            raise ProjectError("Notes directory unavailable", 400)
        stack.enter_context(notes)
        base = _open_category(notes, category, create=True)
        if base is None:
            raise ProjectError("Notes category unavailable", 400)
        stack.enter_context(base)
        name = entry + NOTE_SUFFIX
        try:
            existing = base.read_regular(name)
        except ProjectError as exc:
            raise _unsafe("Unsafe note file") from exc
        if existing is not None and existing == text:
            info = base.stat_regular(name)
            if info is not None:
                return {"saved": False, "updated": _format_mtime(info.st_mtime)}
        try:
            info = base.write_atomic(name, text)
        except ProjectError as exc:
            raise _unsafe("Unsafe note file") from exc
        return {"saved": True, "updated": _format_mtime(info.st_mtime)}

# ---------------------------------------------------------------------------
# History snapshots
# ---------------------------------------------------------------------------

SNAPSHOT_RE = re.compile(r"^(\d{8}-\d{6}-\d{3})(?:-\d+)?\.fountain$")


def _snapshot(project: _Dir, text: str) -> Optional[str]:
    history = project.open_subdir(HISTORY_DIR, create=True)
    if history is None:
        raise _unsafe("History directory unavailable")
    with history:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")[:-3]
        snapshot_id = stamp
        counter = 1
        while True:
            name = "%s%s" % (snapshot_id, SNAPSHOT_SUFFIX)
            try:
                history.create_exclusive(name, text)
                break
            except FileExistsError:
                snapshot_id = "%s-%d" % (stamp, counter)
                counter += 1
        snapshots = []
        for name in history.list_names():
            if not SNAPSHOT_RE.match(name):
                continue
            info = history.lstat(name)
            if info is None or not stat.S_ISREG(info.st_mode):
                continue
            snapshots.append(name)
        snapshots.sort()
        while len(snapshots) > MAX_SNAPSHOTS:
            history.unlink(snapshots.pop(0))
        return snapshot_id

def list_history(root: Path, slug: str) -> List[dict]:
    try:
        project = _open_project(root, slug)
    except ProjectError as exc:
        if exc.status == 404:
            return []
        raise
    with project:
        return _list_history_dir(project)

def read_snapshot(root: Path, slug: str, snapshot_id: str) -> str:
    if not SNAPSHOT_RE.match(snapshot_id + SNAPSHOT_SUFFIX):
        raise ProjectError("Invalid snapshot id", 400)
    try:
        project = _open_project(root, slug)
    except ProjectError as exc:
        if exc.status == 404:
            raise ProjectError("Snapshot not found", 404) from exc
        raise
    with project:
        history = project.open_subdir(HISTORY_DIR)
        if history is None:
            raise ProjectError("Snapshot not found", 404)
        with history:
            try:
                text = history.read_regular(
                    snapshot_id + SNAPSHOT_SUFFIX)
            except ProjectError as exc:
                raise _unsafe("Unsafe snapshot") from exc
            if text is None:
                raise ProjectError("Snapshot not found", 404)
            return text

def restore_snapshot(root: Path, slug: str, snapshot_id: str) -> dict:
    text = read_snapshot(root, slug, snapshot_id)
    return save_script(root, slug, text, snapshot=True)

"""lerqio - local web app for writing Fountain screenplays.

Usage:
    python3 app.py [--workspace DIR] [--host HOST] [--port PORT]

Default bind is 127.0.0.1 (local only). With --host 0.0.0.0 the server prints a
LAN URL and a random access token; non-loopback requests must present the
token as a cookie (set by visiting /?token=...) or an Authorization header.
"""

from __future__ import annotations

import argparse
import http.cookies
import json
import mimetypes
import secrets
import socket
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional

import fdx
import fountain
import projects

WEB_DIR = Path(__file__).resolve().parent / "web"
DEFAULT_PORT = 8000
MAX_BODY_BYTES = 6 * 1024 * 1024
LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost"}


def is_loopback(address: str) -> bool:
    return address in LOCAL_HOSTS or address.startswith("127.")


class AppContext:
    def __init__(self, workspace: Path, token: Optional[str] = None,
                 allow_remote: bool = False):
        self.workspace = workspace
        self.token = token
        self.allow_remote = allow_remote


class Handler(BaseHTTPRequestHandler):
    server_version = "lerqio"
    ctx: AppContext

    # -- plumbing ---------------------------------------------------------

    def log_message(self, fmt, *args):
        if getattr(self.server, "verbose", False):
            super().log_message(fmt, *args)

    def _send(self, status: int, body: bytes, content_type: str,
              headers: Optional[dict] = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload, headers: Optional[dict] = None) -> None:
        body = json.dumps(payload).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8", headers)

    def _error(self, status: int, message: str) -> None:
        self._json(status, {"error": message})

    def _read_body(self) -> bytes:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise projects.ProjectError("Invalid Content-Length", 400)
        if length < 0 or length > MAX_BODY_BYTES:
            raise projects.ProjectError("Request body too large", 413)
        return self.rfile.read(length) if length else b""

    def _read_json(self) -> dict:
        raw = self._read_body()
        if not raw:
            return {}
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise projects.ProjectError("Invalid JSON body", 400)
        if not isinstance(data, dict):
            raise projects.ProjectError("JSON body must be an object", 400)
        return data

    # -- authentication ---------------------------------------------------

    def _authorised(self) -> bool:
        ctx: AppContext = self.server.ctx
        if not ctx.allow_remote or not ctx.token:
            return True
        if is_loopback(self.client_address[0]):
            return True
        if self.headers.get("Authorization") == "Bearer " + ctx.token:
            return True
        cookie = http.cookies.SimpleCookie(self.headers.get("Cookie", ""))
        return "lerqio_token" in cookie and \
            secrets.compare_digest(cookie["lerqio_token"].value, ctx.token)

    def _require_auth(self) -> bool:
        if self._authorised():
            return True
        if self.path.startswith("/api/"):
            self._error(401, "Access token required")
        else:
            self._send(401, b"Access token required", "text/plain; charset=utf-8")
        return False

    # -- routing ----------------------------------------------------------

    def do_GET(self):
        if not self._require_auth():
            return
        parsed = urllib.parse.urlparse(self.path)
        path = urllib.parse.unquote(parsed.path)
        query = urllib.parse.parse_qs(parsed.query)
        try:
            self._route_get(path, query)
        except projects.ProjectError as exc:
            self._error(exc.status, str(exc))
        except Exception:  # pragma: no cover - defensive
            self._error(500, "Internal server error")

    def do_POST(self):
        if not self._require_auth():
            return
        parsed = urllib.parse.urlparse(self.path)
        path = urllib.parse.unquote(parsed.path)
        try:
            self._route_post(path)
        except projects.ProjectError as exc:
            self._error(exc.status, str(exc))
        except Exception:  # pragma: no cover - defensive
            self._error(500, "Internal server error")

    def do_PUT(self):
        if not self._require_auth():
            return
        parsed = urllib.parse.urlparse(self.path)
        path = urllib.parse.unquote(parsed.path)
        try:
            self._route_put(path)
        except projects.ProjectError as exc:
            self._error(exc.status, str(exc))
        except Exception:  # pragma: no cover - defensive
            self._error(500, "Internal server error")

    def do_DELETE(self):
        if not self._require_auth():
            return
        parsed = urllib.parse.urlparse(self.path)
        path = urllib.parse.unquote(parsed.path)
        try:
            self._route_delete(path)
        except projects.ProjectError as exc:
            self._error(exc.status, str(exc))
        except Exception:  # pragma: no cover - defensive
            self._error(500, "Internal server error")

    # -- GET --------------------------------------------------------------

    def _route_get(self, path: str, query: dict) -> None:
        root = self.server.ctx.workspace

        if path in ("/", "/index.html"):
            token = (query.get("token") or [""])[0]
            ctx: AppContext = self.server.ctx
            if ctx.allow_remote and ctx.token and token:
                if not secrets.compare_digest(token, ctx.token):
                    return self._send(401, b"Invalid access token",
                                      "text/plain; charset=utf-8")
                return self._send(
                    200, (WEB_DIR / "index.html").read_bytes(),
                    "text/html; charset=utf-8",
                    {"Set-Cookie": "lerqio_token=%s; Path=/; HttpOnly; SameSite=Lax" % token,
                     "Cache-Control": "no-cache"})
            return self._static("index.html")
        if path == "/manifest.json":
            return self._static("manifest.json", "application/manifest+json")
        if path == "/sw.js":
            return self._static("sw.js", "text/javascript; charset=utf-8")
        if path in ("/favicon.ico", "/apple-touch-icon.png"):
            return self._static(path[1:])
        if path.startswith("/api/projects"):
            return self._api_get_projects(root, path, query)
        if path.startswith("/static/"):
            return self._static(path[len("/static/"):])
        self._error(404, "Not found")

    def _api_get_projects(self, root: Path, path: str, query: dict) -> None:
        parts = [p for p in path.split("/") if p]
        # /api/projects
        if parts == ["api", "projects"]:
            return self._json(200, {"projects": projects.list_projects(root)})
        if len(parts) < 3:
            raise projects.ProjectError("Not found", 404)
        slug = parts[2]
        rest = parts[3:]

        if not rest:
            return self._json(200, projects.load_project(root, slug))
        if rest == ["render"]:
            return self._json(200, self._render(root, slug))
        if rest == ["export"]:
            return self._export(root, slug, query)
        if rest == ["history"]:
            return self._json(200, {"history": projects.list_history(root, slug)})
        if len(rest) == 2 and rest[0] == "history":
            text = projects.read_snapshot(root, slug, rest[1])
            return self._json(200, {"id": rest[1], "script": text})
        if rest == ["notes"]:
            return self._json(200, {"categories": projects.list_notes(root, slug)})
        if len(rest) == 3 and rest[0] == "notes":
            text = projects.read_note(root, slug, rest[1], rest[2])
            return self._json(200, {"category": rest[1], "name": rest[2],
                                    "text": text})
        raise projects.ProjectError("Not found", 404)

    def _render(self, root: Path, slug: str) -> dict:
        project = projects.load_project(root, slug)
        result = self._render_text(project["script"])
        result["updated"] = project["updated"]
        return result

    def _render_text(self, script_text: str) -> dict:
        script = fountain.parse(script_text)
        pages = fountain.paginate(script.elements)
        html = fountain.render_pages(script, pages)
        stats = fountain.analyse(script, pages)
        return {"html": html, "stats": stats}

    def _export(self, root: Path, slug: str, query: dict) -> None:
        fmt = (query.get("format") or ["fountain"])[0]
        project = projects.load_project(root, slug)
        script_text = project["script"]
        title = project["title"]
        script = fountain.parse(script_text)
        safe_name = projects.slugify(title)

        if fmt == "fountain":
            return self._send(
                200, script_text.encode("utf-8"), "text/plain; charset=utf-8",
                {"Content-Disposition": 'attachment; filename="%s.fountain"' % safe_name})
        if fmt == "html":
            body = fountain.to_html(script_text, title)
            return self._send(
                200, body.encode("utf-8"), "text/html; charset=utf-8",
                {"Content-Disposition": 'attachment; filename="%s.html"' % safe_name})
        if fmt == "fdx":
            body = fdx.to_fdx(script)
            return self._send(
                200, body.encode("utf-8"), "application/xml; charset=utf-8",
                {"Content-Disposition": 'attachment; filename="%s.fdx"' % safe_name})
        raise projects.ProjectError("Unknown export format", 400)

    # -- POST -------------------------------------------------------------

    def _route_post(self, path: str) -> None:
        root = self.server.ctx.workspace
        parts = [p for p in path.split("/") if p]
        if parts == ["api", "projects"]:
            data = self._read_json()
            project = projects.create_project(
                root, data.get("title", ""), data.get("author", ""))
            return self._json(201, project)
        if len(parts) == 4 and parts[:2] == ["api", "projects"] and \
                parts[3] == "render":
            data = self._read_json()
            script_text = data.get("script")
            if not isinstance(script_text, str):
                raise projects.ProjectError("Missing 'script' field", 400)
            projects.load_project(root, parts[2])  # ensure project exists
            return self._json(200, self._render_text(script_text))
        if len(parts) == 4 and parts[:2] == ["api", "projects"] and \
                parts[3] == "restore":
            data = self._read_json()
            result = projects.restore_snapshot(root, parts[2], data.get("id", ""))
            return self._json(200, result)
        raise projects.ProjectError("Not found", 404)

    # -- PUT --------------------------------------------------------------

    def _route_put(self, path: str) -> None:
        root = self.server.ctx.workspace
        parts = [p for p in path.split("/") if p]
        if len(parts) == 4 and parts[:2] == ["api", "projects"] and \
                parts[3] == "meta":
            data = self._read_json()
            result = projects.update_meta(root, parts[2], data)
            return self._json(200, result)
        if len(parts) == 4 and parts[:2] == ["api", "projects"] and \
                parts[3] == "script":
            data = self._read_json()
            if "script" not in data:
                raise projects.ProjectError("Missing 'script' field", 400)
            result = projects.save_script(
                root, parts[2], data["script"], snapshot=data.get("snapshot", True))
            return self._json(200, result)
        if len(parts) == 6 and parts[:2] == ["api", "projects"] and \
                parts[3] == "notes":
            data = self._read_json()
            if "text" not in data:
                raise projects.ProjectError("Missing 'text' field", 400)
            result = projects.save_note(
                root, parts[2], parts[4], parts[5], data["text"])
            return self._json(200, result)
        raise projects.ProjectError("Not found", 404)

    # -- DELETE -----------------------------------------------------------

    def _route_delete(self, path: str) -> None:
        root = self.server.ctx.workspace
        parts = [p for p in path.split("/") if p]
        if len(parts) == 3 and parts[:2] == ["api", "projects"]:
            projects.delete_project(root, parts[2])
            return self._json(200, {"deleted": True})
        raise projects.ProjectError("Not found", 404)

    # -- static -----------------------------------------------------------

    def _static(self, relative: str, content_type: Optional[str] = None) -> None:
        candidate = (WEB_DIR / relative).resolve()
        if WEB_DIR not in candidate.parents or not candidate.is_file():
            return self._error(404, "Not found")
        if content_type is None:
            content_type = mimetypes.guess_type(candidate.name)[0] or \
                "application/octet-stream"
        if content_type.startswith("text/") or content_type in (
                "application/javascript", "application/json"):
            if "charset=" not in content_type:
                content_type += "; charset=utf-8"
        cache = "no-cache" if candidate.name in ("index.html", "sw.js") \
            else "public, max-age=3600"
        self._send(200, candidate.read_bytes(), content_type,
                   {"Cache-Control": cache})


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def make_server(workspace: Path, host: str = "127.0.0.1", port: int = DEFAULT_PORT,
                verbose: bool = False) -> Server:
    allow_remote = not is_loopback(host)
    token = secrets.token_urlsafe(24) if allow_remote else None
    ctx = AppContext(workspace, token=token, allow_remote=allow_remote)
    handler = type("BoundHandler", (Handler,), {"ctx": ctx})
    server = Server((host, port), handler)
    server.verbose = verbose
    server.ctx = ctx
    return server


def lan_address() -> Optional[str]:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except OSError:
        return None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="lerqio screenplay editor")
    parser.add_argument("--workspace", default=None,
                        help="workspace directory (default: ~/.lerqio)")
    parser.add_argument("--host", default="127.0.0.1",
                        help="bind address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT,
                        help="port (default: 8000)")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)

    workspace = projects.workspace_root(args.workspace)
    try:
        server = make_server(workspace, args.host, args.port, args.verbose)
    except OSError as exc:
        print("Cannot start server on %s:%d: %s" % (args.host, args.port, exc),
              file=sys.stderr)
        return 1

    print("lerqio workspace: %s" % workspace)
    port = server.server_address[1]
    if server.ctx.allow_remote:
        host = args.host
        if host in ("0.0.0.0", "::"):
            host = lan_address() or "127.0.0.1"
        print("LAN URL: http://%s:%d/?token=%s" % (host, port, server.ctx.token))
        print("Open the LAN URL once per device to set the access cookie.")
    else:
        print("Local URL: http://%s:%d" % (args.host, port))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

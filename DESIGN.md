# DESIGN.md

Design decisions for lerqio.

## Principles

- **Writer-first.** The editor is the center of the screen; everything else
  supports writing.
- **Local-first, file-first.** A project is a folder with a plain
  `script.fountain` you can open in any text editor. Nothing is locked in a
  database.
- **Zero setup.** `python3 app.py` and a browser. No install, no account, no
  network dependency.
- **One parser.** `fountain.py` is the single source of truth for parsing,
  pagination, rendering, and statistics.

## Data model

```
workspace (~/.lerqio, override with --workspace)
  <slug>/
    project.json      title, author, draft_date, contact, target_minutes, timestamps
    script.fountain   the screenplay (canonical)
    history/          YYYYMMDD-HHMMSS-mmm.fountain snapshots, newest 50 kept
    notes/            bible/, characters/, world/, research/ — free-form .md
  trash/              deleted projects: <slug>-<timestamp>/ (not listed)
```

Slugs are lowercase alphanumeric with dashes. Creating a project writes an
initial title page and an empty first scene. Renaming a project changes only
`title` in `project.json`; the folder slug is stable so history, notes, and
browser drafts keep working. Deleting moves the folder to `trash/`.

## Main flow

Create project → write in the editor → live preview → read scenes/stats/checks
→ Save (snapshot) → Export HTML/FDX/Fountain.

## Layout

| Width | Layout |
|---|---|
| > 1100px | projects sidebar · editor · preview · info column |
| 721–1100px | editor · preview; projects drawer via ☰; bottom tabs switch Write/Preview/Scenes/Info |
| ≤ 720px | one column; bottom tabs Write / Preview / Scenes / Info; preview is its own tab |

- `100dvh` with a `visualViewport` fallback (`--vvh`) so the mobile keyboard
  does not cover the editor.
- Safe-area insets for the bottom tabs and toast.
- Editor font size is 16px on mobile to avoid browser zoom on focus.
- Touch targets are at least 44px; no hover-only actions.
- Dual dialogue stacks vertically under 600px; preview never scrolls
  horizontally.
- Toolbar chips insert Fountain blocks at the cursor.

## Visual style

- Warm paper palette: `#f4f1ea` background, `#241f1a` ink, `#8a3b12` accent.
- Sans-serif UI, monospace editor, Courier preview.
- Focus rings are always visible; color contrast meets WCAG AA for body text.

## Autosave and history

- Debounce 800ms after typing, plus save on blur, tab hide, and page hide.
- An unsaved draft is mirrored to `localStorage` per project and restored if
  the server copy differs; it is cleared after a successful save.
- Every save that changes the file snapshots the previous content. History is
  capped at 50 snapshots per project.
- Restoring a snapshot first saves the current content as a snapshot.

## Preview and statistics

- Preview requests are debounced 300ms and cancelled with `AbortController`;
  the server parses the unsaved text sent in the request body.
- Stats come from `fountain.analyse`: page count (from the paginator), minutes
  estimate (1 page ≈ 1 minute), scenes, characters, locations, and the outline.
- Checks: missing `INT/EXT` prefix, missing time of day, location case
  mismatch, dialogue before the first scene, duplicate scene numbers.

## Notes and outline

- Notes are plain `.md` files under `notes/<category>/` with four fixed
  categories: `bible`, `characters`, `world`, `research`. `overview` is the
  default entry; any extra `.md` file in a category folder is listed.
- Notes never reach the parser and never modify the script. They autosave with
  the same 800ms debounce, are not snapshotted, and are not exported.
- The Outline panel is derived from the script on every render: Section
  Headings (indented by depth, clamped 1-4) and Synopses in document order.
  Nothing is stored for it.
- Notes live in a dialog so desktop and mobile share one implementation; on
  phones the list moves above the textarea.

## LAN access

- Default bind `127.0.0.1`. `--host 0.0.0.0` generates a random token and
  prints a LAN URL with `?token=...`.
- Visiting the token URL sets an HttpOnly cookie; non-loopback requests without
  the cookie or a Bearer token are rejected. Loopback is always allowed.
- No HTTPS; intended for trusted home/office Wi-Fi. For remote access use a
  tunnel or reverse proxy outside lerqio.

## PWA

- `manifest.json` + service worker cache the app shell (HTML, CSS, JS, icon).
- Navigation is network-first so updates load immediately.
- The service worker is not registered on `localhost`/`127.0.0.1`, so dev
  reloads never hit a stale cache. Bump `CACHE` in `web/sw.js` only when cutting
  a release.
- Offline editing/sync is explicitly out of scope for phase 1.

## Non-goals

Cloud sync, accounts, real-time collaboration, AI writing, WYSIWYG editing,
FDX import, offline sync, native mobile apps.

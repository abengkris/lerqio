# Fountain syntax support

`fountain.py` is a Python port of the parser rules in
[`FastFountainParser.m`](https://github.com/nyousefi/Fountain/blob/master/Fountain/FastFountainParser.m).
This page lists what lerqio understands.

## Title page

At the top of the file, before the first blank line, one or more `Key: value`
lines. Multi-line values use an indented (two spaces or a tab) line after a
`Key:` line. `Author` is stored as `authors`.

```
Title: My Film
Author: Jane Doe
Draft date: 2026-01-01
Contact:
  jane@example.com
```

## Body elements

| Syntax | Element | Notes |
|---|---|---|
| `INT. HOUSE - DAY` | Scene Heading | `INT`, `EXT`, `EST`, `INT/EXT`, `I/E`; also space or dash separators, case-insensitive. Must follow a blank line. |
| `.KITCHEN` | Scene Heading | Forced; a single `.` at line start. `..` is not forced. |
| `#12#` at end of a heading | Scene number | Stored on the heading, shown left and right in preview/HTML, exported to FDX. |
| `Action line` | Action | Blank-line separated. Consecutive non-blank lines merge into one action. |
| `!Action` | Action | Forced. |
| `> Centered <` | Centered Action | `>` and trailing `<`. |
| `ADAM` | Character | Uppercase line followed by a non-blank line. `(V.O.)`, `(O.S.)`, `(cont'd)` allowed. |
| `@McDUCK` | Character | Forced. |
| `EVE ^` | Dual dialogue | Caret at end marks this cue and the previous cue as dual. |
| `(nervous)` | Parenthetical | Inside a dialogue block. |
| `Dialogue text` | Dialogue | Continuation lines join with newlines; a line of two spaces is a blank line inside dialogue. |
| `CUT TO:` | Transition | Any line ending in `TO:`. |
| `FADE OUT.` | Transition | `FADE OUT.`, `CUT TO BLACK.`, `FADE TO BLACK.` |
| `> SMASH CUT TO:` | Transition | Forced. |
| `~Lyric line` | Lyrics | Rendered italic, indented like dialogue. |
| `# Act One` | Section Heading | Depth = number of `#`. Shown in the Outline panel. Not rendered in preview/HTML/FDX. |
| `= Synopsis` | Synopsis | Shown in the Outline panel. Not rendered in preview/HTML/FDX. |
| `[[A note]]` | Comment | Only when alone on its line after a blank line. Inline `[[notes]]` are stripped from rendered text. |
| `/* ... */` | Boneyard | Inline or multi-line; ignored in output. |
| `===` | Page Break | Three or more `=`. Forces a new page. |

## Inline styling

Rendered in HTML and FDX, stripped from plain text output:

| Markup | HTML | FDX |
|---|---|---|
| `*italic*` | `<em>` | `Style="Italic"` |
| `**bold**` | `<strong>` | `Style="Bold"` |
| `_underline_` | `<u>` | `Style="Underline"` |
| `***both***` | `<strong><em>` | `Style="Bold+Italic"` |

## Deliberate differences from the reference parser

- **Inline styling is parsed at render time.** The reference implementation
  keeps styling markup in the text and leaves it to the renderer; lerqio does
  the same, but exposes `inline(text)` as a single function used by both HTML
  and FDX.
- **Title page detection requires a real `Key:` directive.** A script that
  merely starts with a blank line or a transition (`CUT TO:`) is treated as
  body text, not a title page.
- **Multi-line `[[...]]` notes are not recognized** as a single Comment element
  (same as the reference parser's single-line rule); they remain Action.
- **Page count uses layout rules, not a full text layout engine.** See
  [`export.md`](export.md).

## Pagination

`paginate(elements)` ports the layout constants and break rules from
`FNPaginator.m`:

- US Letter, 1" top/bottom margins, Courier 12pt, 12pt line height.
- Element widths: Action/Scene Heading/Transition 430pt, Character/Dialogue
  250pt, Parenthetical 212pt.
- Space before: 2 lines for Scene Heading, 1 line for Action, Character,
  Transition.
- Scene headings keep with the following element.
- Character + dialogue blocks are kept together when they fit; otherwise the
  dialogue splits at a sentence boundary with `(MORE)` and `(CONT'D)`.
- Explicit page breaks start a new page.

Character widths are converted to monospaced character counts (Courier 12pt is
7.2pt per character), which matches the reference behavior for monospaced
text.

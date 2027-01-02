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

Inline markup is tokenized once by `inline_runs(text)`; HTML and FDX consume
those runs (see [`export.md`](export.md)). Plain text output uses
`visible_text(text)`.

| Markup | HTML | FDX |
|---|---|---|
| `*italic*` | `<em>` | `Style="Italic"` |
| `**bold**` | `<strong>` | `Style="Bold"` |
| `_underline_` | `<u>` | `Style="Underline"` |
| `***both***` | `<strong><em>` | `Style="Bold+Italic"` |
| `**_x_**` | `<strong><u>` | `Style="Bold+Underline"` |
| `*_x_*` | `<em><u>` | `Style="Italic+Underline"` |
| `_***x***_` | `<strong><em><u>` | `Style="Bold+Italic+Underline"` |

Combined FDX style names are lerqio's deterministic serialization (`Bold`,
`Italic`, `Underline`, joined with `+` in that order). They are not verified
against the Final Draft application or its complete style schema.

### Inline tokenizer

`inline_runs(text)` is the canonical inline tokenizer. It returns a list of
`InlineRun` values:

- `text`: visible text, with markup delimiters and hidden spans removed
- `bold`, `italic`, `underline`: boolean style flags that can combine

Interfaces:

- `inline_runs(text)` returns the styled runs.
- `visible_text(text)` returns the concatenation of `run.text`.
- `inline(text)` is the HTML adapter used by element and title-page HTML.
- `fdx._text_nodes(text)` consumes `inline_runs(text)` directly for FDX.

Supported behavior:

- Delimiters: `*` width 1 is italic, `**` width 2 is bold, `***` width 3 is
  bold+italic, and `_` width 1 is underline. Other widths (`****`, `__`,
  `___`) are literal.
- Nesting and mixed emphasis: spans nest and combine flags, for example
  `**bold *italic* bold**`, `*italic **bold** italic*`, `_under **bold**_`,
  `_**both**_`, and `_***all***_`. Adjacent different styles produce separate
  runs.
- Escapes: `\` escapes the next character, so `\*`, `\_`, `\[`, `\/`, and
  `\\` are literal; a trailing `\` is literal. An escaped newline emits a
  newline and clears open spans. Hidden spans (`[[...]]`, `/*...*/`) are
  opaque to escapes.
- Hidden spans: closed `[[...]]` inline notes and `/*...*/` boneyards are
  removed from visible output; the first `]]` or `*/` closes the span.
  Multiline closed spans are removed. An unclosed `[[` or `/*` stays literal,
  and a stray `*/` stays literal.
- Newlines: a newline is emitted as a literal `\n` and clears the open
  delimiter stack, so emphasis cannot cross a newline (`*a\nb*` is literal).
- Whitespace: preserved exactly, including repeated and edge spaces. A
  delimiter span cannot start or end with whitespace, so surrounding spaces
  stay unstyled; styled runs produced inside an enclosing span can still
  contain spaces between nested spans.
- Unmatched and malformed markup: unmatched openers or closers remain literal
  visible text; empty or whitespace-only delimiters (`* *`, `**`) are literal;
  delimiter runs that merge with adjacent same-character delimiters can become
  literal (for example `**a***b*`).

Limitations:

- This is a purpose-built screenplay inline tokenizer, not a full CommonMark or
  Fountain emphasis implementation. Flanking rules are a fixed approximation
  (word, punctuation, and whitespace checks), so some unusual delimiter
  combinations stay literal.
- There is no font-width model beyond the paginator's monospaced Courier
  character counts.

## Deliberate differences from the reference parser

- **Inline styling is tokenized once at render time.** The reference
  implementation keeps styling markup in the text and leaves it to the
  renderer; lerqio keeps markup in `Element.text` and exposes `inline_runs(text)`
  as the single tokenizer shared by HTML and FDX, with `visible_text(text)` for
  measurements and analysis.
- **Title page detection requires a real `Key:` directive.** A script that
  merely starts with a blank line or a transition (`CUT TO:`) is treated as
  body text, not a title page.
- **Multi-line `[[...]]` notes are not recognized** as a single Comment element
  (same as the reference parser's single-line rule); they remain Action.
- **Page count uses layout rules, not a full text layout engine.** See below.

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

### Visible-text measurement

`_height()` and `_wrapped_lines()` measure visible text (`visible_text()` or
the attached run text), not raw source text. Inline delimiters, inline notes,
and boneyards therefore do not add characters, wrap lines, or change page
breaks. The monospaced width model itself is unchanged.

### Dialogue fragmentation

When a dialogue block crosses a page boundary, `_split_dialogue_runs()` finds
sentence boundaries in the visible text and `_slice_runs()` cuts the tokenizer
runs at that visible offset, preserving bold/italic/underline flags on both
fragments. `_serialize_runs()` writes styled runs back to balanced Fountain
markup:

- one delimiter span per contiguous styled range per line (styles do not cross
  newlines), merging bold and italic ranges into `***` when they coincide
- combined `***` for bold+italic and `_` for underline
- literal `\*_[]/` characters escaped
- an empty `/**/` boneyard inserted between adjacent `*` delimiter tokens so
  the tokenizer does not merge them
- leading/trailing whitespace of a styled range left unstyled, because the
  tokenizer cannot style edge whitespace

`_serialize_fragment()` verifies the serialized text re-tokenizes to the
intended visible text. If serialization cannot preserve it (pathological
literal `*` or `_` adjacency next to styled runs), it falls back to escaped
visible text. That fallback preserves the visible characters but drops styling
for that fragment.

Split dialogue fragments are new `Element` objects created inside the returned
page lists; `paginate()` never mutates the canonical `script.elements`.
Fragments carry the tokenizer runs privately so HTML renders the split dialogue
with its original styles; FDX and analysis continue to read canonical elements.

## Analysis

`analyse(script, pages=None)` reads scene headings and character cues as
visible text: scene heading, prefix, location, and time use
`visible_text(el.text).strip()`, and character names use
`_clean_character(visible_text(el.text))`. Inline markup, notes, and boneyards
therefore do not become part of scene locations, times, or character names.
Element types, source line numbers, duplicate-scene findings, outline text, and
dialogue-before-scene checks keep their existing source-level behavior.

# Export formats

All exports are produced from the same parsed `Script` (`fountain.parse`), so
HTML, FDX, and the in-app preview always agree on element types.

## Fountain (`.fountain`)

The raw source file, unchanged, with a `Content-Disposition` download header.
This is the canonical format — everything else is derived.

## HTML (`.html`)

A standalone, print-ready document (`fountain.to_html`):

- One `<section class="page">` per paginated page, each 8.5×11in with 1"
  margins and a page number.
- Element classes match the reference renderer: `scene-heading`, `action`,
  `character`, `dialogue`, `parenthetical`, `transition`, `lyrics`, `center`,
  `dual-dialogue`, `dual-dialogue-left`, `dual-dialogue-right`, `page-number`.
- Title page rendered as `#script-title`.
- Scene numbers shown left and right of the heading.
- Print CSS: one page per sheet, no shadows.
- Mobile CSS: single column, stacked dual dialogue, no horizontal overflow.
- Comments, synopses, sections, and boneyards are omitted.

### Inline HTML rendering

HTML renders from `fountain.inline_runs(text)` output: normal elements call
`inline(text)` and page-level dialogue fragments use the runs attached by
`paginate()`. `_runs_html()` escapes each run's text with
`html.escape(..., quote=False)` so `&`, `<`, and `>` become entities, then
wraps the escaped text:

- `underline` -> `<u>...</u>`
- `italic` -> `<em>...</em>`
- `bold` -> `<strong>...</strong>`

The wrapping order is underline inside italic inside bold, so combined styles
produce deterministic nesting such as `<strong><em><u>...</u></em></strong>`.
Inline notes (`[[...]]`) and boneyards (`/*...*/`) are already absent from the
run text. Newlines inside an element become `<br>` after escaping (title-page
values keep literal newlines; see below). Repeated and edge whitespace is
preserved. Element prefix markers (`@`, `.`, `~`, `!`) are stripped before
tokenization, matching the parser's element meaning.

Use the browser's print dialog ("Save as PDF") to produce a PDF.

## Final Draft (`.fdx`)

`fdx.to_fdx(script)` writes Final Draft XML following the screenplain layout:

```xml
<FinalDraft DocumentType="Script" Template="No" Version="1">
  <TitlePage>
    <Content>
      <Paragraph Type="Title"><Text>My Film</Text></Paragraph>
      <Paragraph Type="Author"><Text>Jane Doe</Text></Paragraph>
    </Content>
  </TitlePage>
  <Content>
    <Paragraph Type="Scene Heading" Number="1">
      <Text>INT. HOUSE - DAY</Text>
    </Paragraph>
    <Paragraph Type="Action"><Text>Action.</Text></Paragraph>
    <Paragraph Type="Character"><Text>ADAM</Text></Paragraph>
    <Paragraph Type="Dialogue"><Text>Hello.</Text></Paragraph>
    <Paragraph>
      <DualDialogue>
        <Paragraph Type="Character"><Text>EVE</Text></Paragraph>
        <Paragraph Type="Dialogue"><Text>Hi.</Text></Paragraph>
        ...
      </DualDialogue>
    </Paragraph>
  </Content>
</FinalDraft>
```

- Centered action gets `Alignment="Center"`.
- Scene numbers become the `Number` attribute.
- Page breaks, comments, synopses, sections, and boneyards are not exported.
- Output is validated in tests with `xml.etree.ElementTree`.

### Inline FDX rendering

`fdx._text_nodes(text)` consumes the same `fountain.inline_runs(text)` output as
HTML. Each run becomes one or more `<Text>` nodes:

- style flags map to `Style="Bold"`, `Italic`, `Underline`, or combined names
  joined with `+` in the fixed order `Bold+Italic+Underline`
- run text is XML-escaped with `xml.sax.saxutils.escape`; style attributes use
  `quoteattr`
- inline notes and boneyards are already absent from run text
- run text is split on newlines into separate `<Text>` nodes; each non-final
  line's last node gets a trailing `\n`, and the final line has no trailing
  newline
- repeated and edge whitespace is preserved; an interior empty line emits
  `<Text>\n</Text>`, and an empty string emits `<Text></Text>`

Combined style names such as `Bold+Italic+Underline` are lerqio's own
deterministic serialization. They have not been verified against the Final
Draft application or its complete style schema.

### Title-page inline formatting

Both renderers tokenize title-page values with `inline_runs(text)`:

- HTML: `render_title_page()` calls `inline(value)` for each title-page value
  and joins multiple values for the same field with `<br>`.
- FDX: `_title_page()` calls `_text_nodes(value)` and emits each value as its
  own `<Paragraph>` under the field's FDX type (`Title`, `Credit`, `Author`,
  `Source`, `Draft date`, `Contact`, `Notes`).

Inline styles, escapes, hidden spans, and whitespace follow the same tokenizer
rules as body elements. HTML and FDX do not share a title-page serializer, so
newlines inside a single title-page value remain a literal newline in HTML and
a line break between FDX `<Text>` nodes.

## Pagination and export

Pagination operates on visible text (see
[`fountain-support.md`](fountain-support.md#pagination)). HTML renders the
paginated page fragments, including dialogue split with `(MORE)` / `(CONT'D)`;
FDX exports the canonical `script.elements` without pagination or dialogue
splitting. Analysis (`fountain.analyse`) also reads canonical elements and uses
visible text for scene headings and character cues.

## PDF

There is no direct PDF writer. Print the HTML export from a browser, or use
pandoc/weasyprint on the HTML if you need automation. The pagination already
matches the printed page layout, so printed HTML is the intended PDF path.

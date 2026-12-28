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

- Inline styling becomes `<Text Style="Bold">`, `Italic`, `Underline`, or
  `Bold+Italic`.
- Centered action gets `Alignment="Center"`.
- Scene numbers become the `Number` attribute.
- Page breaks, comments, synopses, sections, and boneyards are not exported.
- Output is validated in tests with `xml.etree.ElementTree`.

## PDF

There is no direct PDF writer. Print the HTML export from a browser, or use
pandoc/weasyprint on the HTML if you need automation. The pagination already
matches the printed page layout, so printed HTML is the intended PDF path.

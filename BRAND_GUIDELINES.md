# lerqio brand guidelines

Version 1.0 · source of truth for the lerqio identity.
The product palette and UI tokens live in [`web/style.css`](web/style.css);
this document does not replace them.

## Brand overview

**lerqio** is a local-first screenplay editor for Fountain files. It is quiet,
fast, and file-first: a place to write, not a platform to manage.

The identity is **editorial, geometric, and cinematic**:

- **Editorial** — a literary serif wordmark, generous space, warm paper.
- **Geometric** — one bold symbol built on a 64-unit grid.
- **Cinematic** — terracotta as the single accent, used where a play of light
  would fall.

**Positioning:** for screenwriters who want a focused, professional workspace
without accounts, cloud lock-in, or a subscription.

**Personality:** calm, precise, literate, warm. Never playful, neon, glossy, or
corporate.

**Tagline:** _Where stories become cinema._ Optional supporting copy, not a
required product UI element.

## Logo concept and construction

The mark is **the Scene Mark**: a screenplay page with a clipped top-right
corner and a play triangle cut from its center.

- The rounded rectangle is a page of script.
- The clipped corner is a turned page — a story in motion.
- The triangle is both a play control and a lens: the moment a page becomes a
  film.

In the primary version the page is **Terracotta** and the triangle is a
**Paper** knockout, so the accent carries the mark itself. The reversed version
uses a **Paper** page on dark surfaces with a **Terracotta** play triangle.

Construction on the symbol's 64 × 64 grid:

| Element | Geometry |
|---|---|
| Page | `15,9` to `49,55`; corner radius `2.5`; top-right corner cut `10 × 10` |
| Play triangle | points `27,24` · `40,32` · `27,40`; 13 × 16 units, optically centered |
| Wordmark | Instrument Serif Regular, lowercase, outlined; -10/1000 em tracking |
| Symbol-to-wordmark gap | 18 units at 64-unit symbol height |
| Logo padding | 4 units inside each viewBox so strokes never clip |

The wordmark is **converted to outlines** in every SVG. It never depends on a
font being installed. The small-size cut uses a 32 × 32 grid: the dog-ear and
triangle are proportionally larger so they remain legible at 16 px.

**Source font:** Instrument Serif Regular (SIL Open Font License 1.1). The font
and its license are kept in
[`assets/brand/build/fonts/`](assets/brand/build/fonts/) for regeneration only;
it is not loaded by the app.

## Logo variations

| File | Preview | Use |
|---|---|---|
| [`lerqio-logo.svg`](assets/brand/logo/lerqio-logo.svg) | ![Primary logo](assets/brand/logo/lerqio-logo.svg) | Primary horizontal lockup on Paper, white, or light neutral backgrounds. Transparent background. |
| [`lerqio-logo-stacked.svg`](assets/brand/logo/lerqio-logo-stacked.svg) | ![Stacked logo](assets/brand/logo/lerqio-logo-stacked.svg) | Square or narrow spaces: covers, title slides, merchandise. |
| [`lerqio-symbol.svg`](assets/brand/logo/lerqio-symbol.svg) | ![Symbol](assets/brand/logo/lerqio-symbol.svg) | Symbol only, when the name is already established nearby. |
| [`lerqio-logo-light.svg`](assets/brand/logo/lerqio-logo-light.svg) | ![Plate logo](assets/brand/logo/lerqio-logo-light.svg) | Primary lockup on a Paper plate. Use on mid-tone, patterned, or photo backgrounds where the transparent primary would lose contrast. |
| [`lerqio-logo-dark.svg`](assets/brand/logo/lerqio-logo-dark.svg) | — | Reversed lockup for Ink or dark neutral backgrounds. Transparent background. |
| [`lerqio-logo-mono.svg`](assets/brand/logo/lerqio-logo-mono.svg) | ![Monochrome logo](assets/brand/logo/lerqio-logo-mono.svg) | Single-color reproduction: newsprint, stamps, engraving, one-color merch. |
| [`lerqio-symbol-dark.svg`](assets/brand/logo/lerqio-symbol-dark.svg) | — | Symbol only for dark backgrounds. |
| [`lerqio-symbol-mono.svg`](assets/brand/logo/lerqio-symbol-mono.svg) | ![Monochrome symbol](assets/brand/logo/lerqio-symbol-mono.svg) | One-color symbol; play triangle is a true knockout. |
| [`lerqio-symbol-small.svg`](assets/brand/logo/lerqio-symbol-small.svg) | ![Small symbol](assets/brand/logo/lerqio-symbol-small.svg) | Small-size cut for 16–32 px use. |

The primary lockup and the symbol on light surfaces are the default. Use the
reversed lockup only on Ink or darker. Use the plate variant when the
background is neither light nor dark enough for a clean edge.

### Clear space

Define **X** as one quarter of the symbol width (16 units on the 64-unit grid).
Keep at least **X** of clear space on every side of any lockup, plate, or
symbol. No text, edge, image, or other logo may enter that area. For the
stacked lockup, apply X to the widest element.

### Minimum sizes

| Asset | Digital minimum | Print minimum |
|---|---|---|
| Horizontal lockup | 120 px wide | 32 mm wide |
| Stacked lockup | 96 px wide | 24 mm wide |
| Symbol | 24 px | 8 mm |
| Small symbol / favicon | 16 px | 5 mm |

Below 28 px, always switch to `lerqio-symbol-small.svg` or `favicon.svg`.
Never shrink the full-detail symbol below 24 px and expect the play triangle to
survive.

## Incorrect logo usage

Do not:

- stretch, squash, rotate, skew, or reposition the symbol relative to the
  wordmark;
- recolor the mark outside the Paper, Ink, Terracotta, or single-ink palette;
- add gradients, bevels, outlines, drop shadows, glow, or textures;
- place the transparent primary lockup on Terracotta, Ink, or a busy photo;
- set the wordmark in another font, change its case to "Lerqio" or "LERQIO",
  or add tracking;
- recreate the logo from the old single-letter `L` icon;
- put the symbol inside another shape, badge, or speech bubble (the supplied
  app-icon tile is the only exception);
- run the tagline into the logo or use it as the logo;
- crop the padding in the supplied SVGs.

## Color palette

These three values are the canonical brand palette and match the application
tokens in `web/style.css`.

| Token | Hex | Role |
|---|---|---|
| Paper | `#F4F1EA` | Primary background, light ink in reversed marks |
| Ink | `#241F1A` | Wordmark, body text, dark surfaces |
| Terracotta | `#8A3B12` | Primary accent, symbol page, links, focus |

Supporting **application** tokens (do not treat them as new brand colors):

| Token | Hex | Use |
|---|---|---|
| `--ink-soft` | `#5C5348` | Secondary text, tagline on Paper |
| `--panel` | `#EBE6DB` | Side panels |
| `--surface` | `#FFFFFF` | Topbar, dialogs, cards |
| `--line` | `#D5CEC0` | Borders and rules |
| `--accent-soft` | `#F0DCCD` | Selected notes, soft accent fills |
| `--ok` / `--warn` / `--error` | `#2F6B3A` / `#8A5A00` / `#A32A2A` | Status only; never brand accents |

Measured contrast (WCAG 2.1):

| Pair | Ratio | Result |
|---|---|---|
| Ink on Paper | 14.48:1 | AAA body text |
| Terracotta on Paper | 6.86:1 | AA body text, strong for the mark |
| Paper on Ink | 14.48:1 | AAA body text |
| Ink-soft on Paper | 6.68:1 | AA body text |
| Terracotta on Ink | 2.11:1 | Do not use for text or the mark |

On dark backgrounds, Terracotta is an accent only next to Paper — as in the
reversed mark, where the Terracotta triangle sits inside a Paper page.

## Typography

- **Wordmark:** Instrument Serif Regular, lower-case `lerqio`, outlined.
  Instrument Serif is an open-licensed display serif; always use the supplied
  artwork, not a live font.
- **Supporting and interface text:** the application's system sans-serif stack
  (`--sans` in `web/style.css`). For generated social images the build script
  uses Lato Regular and Bold (SIL OFL 1.1).
- **Monospace:** reserved for the screenplay editor; Courier remains the
  screenplay preview typeface. Do not use these for brand headlines.
- **Tagline:** "Where stories become cinema." Sentence case, with the closing
  period. Set in Lato or the interface sans at a smaller size than the
  wordmark, Ink-soft on Paper or Paper on Ink. The tagline is optional.

## Background and contrast rules

- Use `lerqio-logo.svg` on Paper, white, or light neutral backgrounds.
- Use `lerqio-logo-dark.svg` on Ink or dark neutral backgrounds.
- Use `lerqio-logo-light.svg` when the background is mid-tone, patterned, or a
  photograph. The Paper plate provides its own contrast.
- Use `lerqio-logo-mono.svg` (or its symbol) when only one ink color is
  available. The play triangle must remain a true knockout, never a second
  color.
- Keep the symbol's Terracotta page on light surfaces; on dark surfaces prefer
  the reversed Paper page with the Terracotta play triangle.
- Do not place the logo on a Terracotta field. Terracotta is the accent, not a
  background.
- On an Ink app tile, use the reversed mark: Paper page, Terracotta triangle.
  The Paper page separates the Terracotta accent from Ink, keeping the
  triangle above the 3:1 non-text threshold.

## Icon usage

The icon uses the symbol only — no wordmark.

| File | Size | Use |
|---|---|---|
| [`icons/favicon.svg`](assets/brand/icons/favicon.svg) | 32 × 32 grid | Browser favicon (SVG). Ink rounded tile, Paper page, Terracotta triangle. |
| `icons/favicon.ico` | 16, 32, 48, 64 px frames | Legacy browser fallback. |
| `icons/icon-192.png` | 192 × 192 | PWA manifest (primary, Ink tile with reversed mark). |
| `icons/icon-512.png` | 512 × 512 | PWA manifest and install prompt. |
| `icons/icon-light-192.png` / `icon-light-512.png` | 192 / 512 | Light-tile variant using the primary mark. |
| `icons/icon.svg` / `icon-light.svg` | vector | Scalable app icon sources. |
| `icons/apple-touch-icon.png` | 180 × 180 | iOS home screen. Opaque, no transparency. |
| [`social/avatar-512.png`](assets/brand/social/avatar-512.png) | 512 × 512 | Profile avatar and square app placements. |

Rules:

- Keep the supplied padding; the tile is part of the icon.
- Do not add text, badges, notification dots, or shadows.
- Do not use the wordmark in a favicon or app icon.
- The supplied icons are `purpose: "any"`. Do not label them maskable unless a
  maskable build with the 80% safe zone is produced.
- `manifest.json` and the service worker reference the PNG icons and favicons
  under `/static/` plus `/favicon.ico` at the root; if you replace them, keep
  those paths intact.

## Tagline usage

- Copy: **Where stories become cinema.**
- Optional. Use it on covers, social images, and README headers, not in the
  editor topbar, dialogs, or buttons.
- Keep it on one line in sentence case with the period. Do not write
  "Where Stories Become Cinema", "Where stories become cinema", or
  "Where stories become cinema!".
- Do not set it inside the logo lockup SVGs. The supplied social PNGs show the
  approved pairing; the SVGs stay clean for flexible layout.

## Correct application

- **Repository social preview:** upload
  [`assets/brand/social/github-social-preview.png`](assets/brand/social/github-social-preview.png)
  (1280 × 640) under GitHub repository settings.
- **Open Graph / link preview:** use
  [`assets/brand/social/og-image.png`](assets/brand/social/og-image.png)
  (1200 × 630). When deployed to a public URL, reference it with an absolute
  URL in `og:image`.
- **Profile avatar:** use `social/avatar-512.png`.
- **Brand cover / deck title:** use
  [`assets/brand/social/brand-cover.png`](assets/brand/social/brand-cover.png)
  (1600 × 900), or build new layouts from the SVG lockups on Paper.
- **Browser and installed app:** `web/index.html` links `/static/favicon.svg`,
  `/favicon.ico`, and `/static/apple-touch-icon.png`; `web/manifest.json`
  declares the 192/512 PNG icons and SVG icon.
- **Application chrome:** the existing topbar keeps its simple terracotta
  `lerqio` text brand. The editor layout, typography, and navigation are not
  redesigned by this identity package. If the topbar is revisited later, use
  the symbol at 20–24 px next to the existing label.

## Asset inventory

```
assets/brand/
  logo/
    lerqio-logo.svg
    lerqio-logo-stacked.svg
    lerqio-symbol.svg
    lerqio-logo-light.svg
    lerqio-logo-dark.svg
    lerqio-logo-mono.svg
    lerqio-symbol-dark.svg
    lerqio-symbol-mono.svg
    lerqio-symbol-small.svg
  icons/
    favicon.svg
    favicon.ico
    icon-192.png
    icon-512.png
    icon-light-192.png
    icon-light-512.png
    icon.svg
    icon-light.svg
    apple-touch-icon.png
  social/
    github-social-preview.png
    og-image.png
    brand-cover.png
    avatar-512.png
  build/
    generate-assets.py
    fonts/
      InstrumentSerif-Regular.ttf
      InstrumentSerif-OFL.txt
```

Runtime copies served by the app live in `web/`:
`favicon.svg`, `favicon.ico`, `apple-touch-icon.png`, `icon-192.png`,
`icon-512.png`, and `icon.svg`. They are generated from the brand sources; do
not hand-edit them.

## Regenerating the assets

Brand assets are committed, so no build step is needed to run lerqio. To change
the artwork, edit `assets/brand/build/generate-assets.py` and run from the
repository root:

```bash
python3 assets/brand/build/generate-assets.py
```

Build-only requirements (not app dependencies):

- Python packages: `fonttools`, `pillow`
- `rsvg-convert` from librsvg
- Lato Regular and Bold installed as system fonts (for social PNG text only)
- Instrument Serif Regular: bundled in `assets/brand/build/fonts/`

The script validates every generated SVG, writes the PNG/ICO raster exports,
and refreshes the runtime copies under `web/`. The app itself remains Python
stdlib only with no build step.

## Licensing

Brand artwork is part of the lerqio repository and distributed under the
repository's MIT license. The outlined wordmark is derived from Instrument
Serif, Copyright 2022 The Instrument Serif Project Authors, licensed under the
SIL Open Font License 1.1; see
[`assets/brand/build/fonts/InstrumentSerif-OFL.txt`](assets/brand/build/fonts/InstrumentSerif-OFL.txt).
The font file is included only for regenerating the outlined artwork and is not
served by the application.

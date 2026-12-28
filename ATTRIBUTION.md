# Attribution

lerqio is MIT-licensed. Portions of it are derived from other MIT-licensed
projects, listed below.

## Fountain reference implementation

- Repository: https://github.com/nyousefi/Fountain
- Authors: Nima Yousefi & John August
- License: MIT (reproduced below)
- Used in:
  - `fountain.py` — parser rules ported from `FastFountainParser.m`, pagination
    rules ported from `FNPaginator.m`, HTML element classes and rendering
    approach from `FNHTMLScript.m` and `ScriptCSS.css`, inline styling patterns
    from `FountainRegexes.m`.
  - `tests/fixtures/*.fountain` — test screenplays copied from `FountainTests/`.
  - `web/style.css` — screenplay preview CSS adapted from `ScriptCSS.css`.

```
Copyright (c) 2012 Nima Yousefi & John August

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Final Draft export convention

- Project: screenplain (https://github.com/vilcans/screenplain)
- Author: Martin Vilcans
- License: MIT
- Used in: `fdx.py` follows screenplain's FDX paragraph layout (`<Paragraph
  Type="...">`, `<Text>` runs, `<DualDialogue>`, `<TitlePage>`).

## Fountain format specification

- https://fountain.io — the format itself is not copyrighted; the reference
  implementation above is the basis for lerqio's parser.

## Brand wordmark typeface

- Font: Instrument Serif Regular — https://github.com/Instrument/instrument-serif
- Authors: The Instrument Serif Project Authors
- License: SIL Open Font License 1.1 (full text in
  `assets/brand/build/fonts/InstrumentSerif-OFL.txt`)
- Used in: the outlined `lerqio` wordmark in `assets/brand/logo/*.svg`. The
  font file is kept only so the outlines can be regenerated and is not served
  by the application.

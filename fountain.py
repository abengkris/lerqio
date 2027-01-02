# Fountain screenplay parser, HTML renderer, paginator and checks.
#
# Portions of this file are a Python port of the parser and paginator logic
# from the Fountain reference implementation (nyousefi/Fountain):
#   Copyright (c) 2012 Nima Yousefi & John August
#   MIT License - see ATTRIBUTION.md
#
# The port keeps the element model and parsing rules of FastFountainParser.m
# and the layout rules of FNPaginator.m, without the Objective-C data model.

from __future__ import annotations

import html
import re
import unicodedata
from collections import deque
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Element model (mirrors FNElement)
# ---------------------------------------------------------------------------

@dataclass
class Element:
    type: str                      # Scene Heading, Action, Character, Dialogue, ...
    text: str
    line: int = 0                  # 1-based line number in the source file
    scene_number: Optional[str] = None
    dual: bool = False
    centered: bool = False
    section_depth: int = 0
    _runs: Optional[List["InlineRun"]] = field(
        default=None, init=False, repr=False, compare=False)


@dataclass
class Script:
    elements: List[Element] = field(default_factory=list)
    title_page: Dict[str, List[str]] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Regular expressions (from FastFountainParser.m / FountainRegexes.m)
# ---------------------------------------------------------------------------

INLINE_DIRECTIVE = re.compile(r"^([^\t\s][^:]+):\s*([^\t\s].*)$")
DIRECTIVE = re.compile(r"^([^\t\s][^:]+):[\t\s]*$")
BLANK_INDENT = re.compile(r"^\s{2}$")
INDENT = re.compile(r"^\s{2,}$")
SCENE_HEADING = re.compile(
    r"^(INT|EXT|EST|(I|INT)\.?/(E|EXT)\.?)[\.\-\s][^\n]+$", re.IGNORECASE)
SCENE_NUMBER = re.compile(r"#([^\n#]*?)#\s*$")
TRANSITION_TO = re.compile(r"[^a-z]*TO:$")
CHARACTER = re.compile(r"^[^a-z]+(\(cont'd\))?$")
PARENTHETICAL = re.compile(r"^\s*\(")
BRACKET_COMMENT = re.compile(r"^\s*\[{2}\s*([^\]\n])+\s*\]{2}\s*$")
PAGE_BREAK = re.compile(r"^={3,}\s*$")
BONEYARD_OPEN = re.compile(r"^/\*")
BONEYARD_CLOSE = re.compile(r"\*/\s*$")
SYNOPSIS_PREFIX = re.compile(r"^\s*={1}")
SECTION_PREFIX = re.compile(r"^\s*#+")
STANDARD_TRANSITIONS = {"FADE OUT.", "CUT TO BLACK.", "FADE TO BLACK."}


# ---------------------------------------------------------------------------
# Parser (port of FastFountainParser.m)
# ---------------------------------------------------------------------------

def parse(text: str) -> Script:
    """Parse Fountain source into a Script."""
    text = text.lstrip("\ufeff")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text + "\n\n"

    script = Script()
    title_page, body = _split_title_page(text)
    prefix = text[:len(text) - len(body)]
    # _parse_body prepends a synthetic blank line (index 0), so source line =
    # index + newlines in the title-page prefix - 1.
    offset = prefix.count("\n") - 1
    script.title_page = title_page
    script.elements = _parse_body(body, offset)
    return script


def _split_title_page(text: str) -> Tuple[Dict[str, List[str]], str]:
    first_blank = text.find("\n\n")
    if first_blank < 0:
        return {}, text
    top = text[:first_blank]
    lines = top.split("\n")
    page: Dict[str, List[str]] = {}
    open_key = ""
    values: List[str] = []

    def close_open() -> None:
        nonlocal open_key, values
        if open_key:
            page.setdefault(open_key, []).extend(values)
            open_key = ""
            values = []

    # A title page must be a top block containing only directives and indented
    # continuations. If anything else appears before the first blank line, the
    # block is ambiguous body text and must be preserved as-is.
    valid = False
    pending_key = ""
    for pos, line in enumerate(lines):
        if line.strip().endswith("TO:") and not INLINE_DIRECTIVE.match(line):
            return {}, text
        inline = INLINE_DIRECTIVE.match(line)
        directive = DIRECTIVE.match(line)
        if inline or directive:
            key = (inline or directive).group(1).lower()
            if key == "author":
                key = "authors"
            pending_key = key
            if inline and inline.group(2).strip():
                valid = True
            elif directive:
                nxt = lines[pos + 1] if pos + 1 < len(lines) else ""
                if nxt.startswith(("  ", "\t")):
                    valid = True
            continue
        if line.startswith(("  ", "\t")) and pending_key:
            continue
        return {}, text
    if not valid:
        return {}, text

    for line in lines:
        if DIRECTIVE.match(line):
            close_open()
            m = DIRECTIVE.match(line)
            open_key = m.group(1).lower()
            if open_key == "author":
                open_key = "authors"
        elif INLINE_DIRECTIVE.match(line):
            close_open()
            m = INLINE_DIRECTIVE.match(line)
            key = m.group(1).lower()
            if key == "author":
                key = "authors"
            page.setdefault(key, []).append(m.group(2))
            open_key = key
        else:
            values.append(line.strip())

    close_open()
    return page, text[first_blank:]


def _has_unclosed_note(text: str) -> bool:
    """Return True if `text` contains an unescaped `[[` with no `]]`."""
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if text.startswith("[[", i):
            close = text.find("]]", i + 2)
            if close == -1:
                return True
            i = close + 2
            continue
        if text.startswith("/*", i):
            close = text.find("*/", i + 2)
            if close == -1:
                i += 2
                continue
            i = close + 2
            continue
        i += 1
    return False


def _parse_body(body: str, offset: int = 0) -> List[Element]:
    source_lines = ("\n" + body).split("\n")
    lines = deque((line, index + offset)
                  for index, line in enumerate(source_lines))
    elements: List[Element] = []
    newlines_before = 0
    in_comment_block = False
    in_dialogue_block = False
    in_note = False
    comment_text: List[str] = []

    def last() -> Optional[Element]:
        return elements[-1] if elements else None

    while lines:
        # Index 0 is a synthetic leading newline; the first entry is line 1.
        line, line_no = lines.popleft()
        candidate = line.lstrip(" \t")

        # Continue an open note across non-empty lines in Action/Dialogue.
        if in_note:
            if line == "":
                in_note = False
                # Fall through so the empty line ends the element normally.
            else:
                prev = last()
                if prev is not None:
                    prev.text = prev.text + "\n" + line
                    in_note = _has_unclosed_note(prev.text)
                    newlines_before = 0
                    continue
                in_note = False

        # Boneyard interior and close line.
        if in_comment_block:
            close_at = candidate.find("*/")
            if close_at == -1:
                comment_text.append(line)
                continue
            inner = candidate[:close_at]
            if inner.strip():
                comment_text.append(inner.strip())
            in_comment_block = False
            elements.append(Element("Boneyard", "\n".join(comment_text),
                                    line_no))
            comment_text = []
            newlines_before = 0
            after = candidate[close_at + 2:]
            if after.strip():
                lines.appendleft((after, line_no))
                newlines_before = 1
            continue

        # Lyrics
        if candidate.startswith("~"):
            prev = last()
            if prev is None:
                elements.append(Element("Lyrics", candidate, line_no))
            else:
                if prev.type == "Lyrics" and newlines_before > 0:
                    elements.append(Element("Lyrics", " ", line_no))
                elements.append(Element("Lyrics", candidate, line_no))
            newlines_before = 0
            continue

        # Forced action
        if line.startswith("!"):
            elements.append(Element("Action", line, line_no))
            in_note = _has_unclosed_note(line)
            newlines_before = 0
            continue

        # Forced character cue
        if candidate.startswith("@"):
            elements.append(Element("Character", candidate, line_no))
            newlines_before = 0
            in_dialogue_block = True
            continue

        # Empty line inside dialogue: two spaces
        if BLANK_INDENT.match(line) and in_dialogue_block:
            newlines_before = 0
            prev = last()
            if prev is not None and prev.type == "Dialogue":
                prev.text = prev.text + "\n" + line
                in_note = _has_unclosed_note(prev.text)
            else:
                elements.append(Element("Dialogue", line, line_no))
                in_note = _has_unclosed_note(line)
            continue

        if INDENT.match(line):
            elements.append(Element("Action", line, line_no))
            in_note = _has_unclosed_note(line)
            newlines_before = 0
            continue

        # Blank line
        if line == "" and not in_comment_block:
            in_dialogue_block = False
            newlines_before += 1
            continue

        # Open boneyard
        if BONEYARD_OPEN.match(candidate):
            close_at = candidate.find("*/", 2)
            if close_at == -1:
                in_comment_block = True
                comment_text = []
                continue
            if not candidate[close_at + 2:].strip():
                inner = candidate.replace("/*", "").replace("*/", "")
                elements.append(Element("Boneyard", inner, line_no))
                newlines_before = 0
                continue
            # Visible text follows the closing delimiter; parse as a normal
            # line so the tokenizer can strip only the hidden span.

        # Page break
        if PAGE_BREAK.match(candidate):
            elements.append(Element("Page Break", candidate, line_no))
            newlines_before = 0
            continue

        # Synopsis
        stripped = candidate.strip()
        if stripped and stripped.startswith("="):
            content = SYNOPSIS_PREFIX.sub("", candidate, count=1)
            elements.append(Element("Synopsis", content, line_no))
            continue

        # Note: [[comment]] on its own line after a blank line
        if newlines_before > 0 and BRACKET_COMMENT.match(candidate):
            content = candidate.replace("[[", "").replace("]]", "").strip()
            elements.append(Element("Comment", content, line_no))
            continue

        # Section heading
        if stripped and stripped.startswith("#"):
            m = SECTION_PREFIX.match(candidate)
            depth = len(m.group(0).strip()) if m else 1
            content = candidate[m.end():] if m else candidate
            if not content:
                continue
            elements.append(Element("Section Heading", content, line_no,
                                    section_depth=depth))
            newlines_before = 0
            continue

        # Forced scene heading
        if len(candidate) > 1 and candidate[0] == "." and candidate[1].isalnum():
            scene_number = None
            m = SCENE_NUMBER.search(candidate)
            content = candidate
            if m:
                scene_number = m.group(1)
                content = SCENE_NUMBER.sub("", content)
            content = content[1:].strip()
            elements.append(Element("Scene Heading", content, line_no,
                                    scene_number=scene_number))
            newlines_before = 0
            continue

        # Scene heading
        if newlines_before > 0 and SCENE_HEADING.match(candidate):
            scene_number = None
            content = candidate
            m = SCENE_NUMBER.search(candidate)
            if m:
                scene_number = m.group(1)
                content = SCENE_NUMBER.sub("", content)
            elements.append(Element("Scene Heading", content.rstrip(), line_no,
                                    scene_number=scene_number))
            newlines_before = 0
            continue

        # Transition: ... TO:
        if TRANSITION_TO.search(candidate):
            elements.append(Element("Transition", candidate, line_no))
            newlines_before = 0
            continue

        # Transition: FADE OUT. etc.
        if candidate.strip() in STANDARD_TRANSITIONS:
            elements.append(Element("Transition", candidate, line_no))
            newlines_before = 0
            continue

        # Forced transition or centered text
        if candidate.startswith(">"):
            if len(candidate) > 1 and candidate.endswith("<"):
                content = candidate[1:-1].strip()
                elements.append(Element("Action", content, line_no, centered=True))
            else:
                elements.append(Element("Transition", candidate[1:].strip(), line_no))
            newlines_before = 0
            continue

        # Character cue
        if (newlines_before > 0 and not candidate.startswith(".")
                and CHARACTER.match(candidate)):
            nxt = lines[0][0] if lines else ""
            if nxt != "":
                newlines_before = 0
                text_line = candidate
                dual = bool(re.search(r"\^\s*$", candidate))
                if dual:
                    text_line = re.sub(r"\s*\^\s*$", "", candidate)
                    for prev in reversed(elements):
                        if prev.type == "Character":
                            prev.dual = True
                            break
                elements.append(Element("Character", text_line, line_no, dual=dual))
                in_dialogue_block = True
                continue

        # Dialogue and parentheticals
        if in_dialogue_block:
            if newlines_before == 0 and PARENTHETICAL.match(candidate):
                elements.append(Element("Parenthetical", candidate, line_no))
                continue
            prev = last()
            if prev is not None and prev.type == "Dialogue":
                prev.text = prev.text + "\n" + candidate
                in_note = _has_unclosed_note(prev.text)
            else:
                elements.append(Element("Dialogue", candidate, line_no))
                in_note = _has_unclosed_note(candidate)
            continue

        # Unseparated lines merge into the previous element
        if newlines_before == 0 and elements:
            prev = elements[-1]
            if prev.type == "Scene Heading":
                prev.type = "Action"
            prev.text = prev.text + "\n" + line
            newlines_before = 0
            if prev.type in ("Action", "Dialogue"):
                in_note = _has_unclosed_note(prev.text)
            continue

        elements.append(Element("Action", line, line_no))
        in_note = _has_unclosed_note(line)
        newlines_before = 0

    return elements


# ---------------------------------------------------------------------------
# Pagination (layout rules ported from FNPaginator.m)
# ---------------------------------------------------------------------------

PAGE_HEIGHT = 647          # US Letter 792pt minus 1" top/bottom margins
LINE_HEIGHT = 12           # Courier 12pt
CHARS_PER_POINT = 1 / 7.2  # Courier 12pt advance width

SPACE_BEFORE = {
    "Scene Heading": 2,
    "Action": 1,
    "General": 1,
    "Character": 1,
    "Transition": 1,
}

WIDTHS = {
    "Action": 430,
    "General": 430,
    "Scene Heading": 430,
    "Transition": 430,
    "Character": 250,
    "Dialogue": 250,
    "Parenthetical": 212,
    "Lyrics": 250,
    "Centered": 430,
}

DIALOGUE_TYPES = ("Character", "Dialogue", "Parenthetical")


def _width_chars(element_type: str) -> int:
    return max(1, int(WIDTHS.get(element_type, 430) * CHARS_PER_POINT))


def _wrapped_visible_lines(text: str, max_chars: int) -> int:
    total = 0
    for raw in text.split("\n"):
        words = raw.split(" ")
        if not words:
            total += 1
            continue
        line_len = 0
        lines = 1
        for word in words:
            if line_len == 0:
                line_len = len(word)
                while line_len > max_chars:
                    lines += 1
                    line_len -= max_chars
            elif line_len + 1 + len(word) <= max_chars:
                line_len += 1 + len(word)
            else:
                lines += 1
                line_len = len(word)
                while line_len > max_chars:
                    lines += 1
                    line_len -= max_chars
        total += lines
    return total


def _wrapped_lines(text: str, max_chars: int) -> int:
    return _wrapped_visible_lines(visible_text(text), max_chars)


def _element_runs(element: Element) -> List["InlineRun"]:
    if element._runs is not None:
        return element._runs
    return inline_runs(element.text)


def _element_visible_text(element: Element) -> str:
    if element._runs is not None:
        return "".join(run.text for run in element._runs)
    return visible_text(element.text)


def _height(element: Element) -> int:
    text = _element_visible_text(element)
    if not text:
        return 0
    lines = _wrapped_visible_lines(text, _width_chars(element.type))
    return lines * LINE_HEIGHT


def _space_before(element: Element) -> int:
    return SPACE_BEFORE.get(element.type, 0) * LINE_HEIGHT


def _is_dialogue_block(elements: List[Element], start: int) -> int:
    """Return index just past the dialogue block starting at `start`."""
    j = start
    while j < len(elements) and elements[j].type in DIALOGUE_TYPES:
        j += 1
    return j


_FOUNTAIN_ESCAPES = set("\\*_[]/")

def _escape_visible_text(text: str) -> str:
    out: List[str] = []
    for ch in text:
        if ch in _FOUNTAIN_ESCAPES:
            out.append("\\" + ch)
        else:
            out.append(ch)
    return "".join(out)

def _slice_runs(runs: List["InlineRun"], start: int,
                end: int) -> List["InlineRun"]:
    sliced: List["InlineRun"] = []
    pos = 0
    for run in runs:
        run_end = pos + len(run.text)
        lo = max(start, pos)
        hi = min(end, run_end)
        if lo < hi:
            sliced.append(InlineRun(
                run.text[lo - pos:hi - pos],
                bold=run.bold, italic=run.italic, underline=run.underline))
        pos = run_end
        if pos >= end:
            break
    return sliced

def _serialize_runs(runs: List["InlineRun"]) -> str:
    """Serialize styled runs back to balanced Fountain inline markup."""
    chars: List[str] = []
    masks: List[int] = []
    for run in runs:
        mask = ((1 if run.bold else 0) | (2 if run.italic else 0)
                | (4 if run.underline else 0))
        for ch in run.text:
            chars.append(ch)
            masks.append(mask)
    n = len(chars)
    groups: Dict[Tuple[int, int, str], List[int]] = {}
    for bit in (1, 2, 4):
        i = 0
        while i < n:
            if chars[i] == "\n" or not (masks[i] & bit):
                i += 1
                continue
            start = i
            while i < n and chars[i] != "\n" and (masks[i] & bit):
                i += 1
            end = i
            while start < end and chars[start].isspace():
                start += 1
            while end > start and chars[end - 1].isspace():
                end -= 1
            if start < end:
                key = (start, end, "_" if bit == 4 else "*")
                groups.setdefault(key, []).append(bit)
    intervals: List[Tuple[int, int, str, int]] = []
    for (start, end, delimiter_char), bits in groups.items():
        if delimiter_char == "_":
            token, priority = "_", 1
        else:
            combined = 0
            for bit in bits:
                combined |= bit
            if combined == 3:
                token = "***"
            elif combined == 1:
                token = "**"
            else:
                token = "*"
            priority = 0
        intervals.append((start, end, token, priority))
    starts: Dict[int, List[Tuple[int, str, int]]] = {}
    for start, end, token, priority in intervals:
        starts.setdefault(start, []).append((end, token, priority))
    out: List[str] = []
    stack: List[Tuple[int, str]] = []
    last_star_token = False

    def emit_token(token: str) -> None:
        nonlocal last_star_token
        is_star = token[0] == "*"
        if is_star and last_star_token:
            out.append("/**/")
        out.append(token)
        last_star_token = is_star

    for pos in range(n + 1):
        while stack and stack[-1][0] == pos:
            emit_token(stack.pop()[1])
        if pos == n:
            break
        for end, token, priority in sorted(
                starts.get(pos, []), key=lambda item: (-item[0], item[2])):
            emit_token(token)
            stack.append((end, token))
        ch = chars[pos]
        if ch in _FOUNTAIN_ESCAPES:
            out.append("\\" + ch)
        else:
            out.append(ch)
        last_star_token = False
    while stack:
        emit_token(stack.pop()[1])
    return "".join(out)

def _serialize_fragment(runs: List["InlineRun"]) -> str:
    visible = "".join(run.text for run in runs)
    serialized = _serialize_runs(runs)
    if visible_text(serialized) != visible:
        return _escape_visible_text(visible)
    return serialized

def _split_dialogue_runs(element: Element,
                         available_lines: int
                         ) -> Tuple[List["InlineRun"], List["InlineRun"]]:
    runs = _element_runs(element)
    visible = "".join(run.text for run in runs)
    sentences = re.findall(r".+?[.!?]+\s*", visible)
    if not sentences:
        return [], runs
    matched = len("".join(sentences))
    if matched < len(visible):
        sentences.append(visible[matched:])
    max_chars = _width_chars(element.type)
    kept: List[str] = []
    for sentence in sentences:
        candidate = "".join(kept) + sentence
        if _wrapped_visible_lines(candidate, max_chars) > available_lines:
            break
        kept.append(sentence)
    offset = len("".join(kept))
    return _slice_runs(runs, 0, offset), _slice_runs(runs, offset, len(visible))

def _split_dialogue(element: Element, available_lines: int) -> Tuple[str, str]:
    """Split dialogue text at a sentence boundary that fits available lines."""
    pre_runs, post_runs = _split_dialogue_runs(element, available_lines)
    if not pre_runs:
        return "", element.text
    post = _serialize_fragment(post_runs) if post_runs else ""
    return _serialize_fragment(pre_runs), post


def paginate(elements: List[Element]) -> List[List[Element]]:
    """Split elements into pages using the layout rules of FNPaginator.m."""
    pages: List[List[Element]] = []
    page: List[Element] = []
    y = 0
    i = 0
    n = len(elements)

    def close_page() -> None:
        nonlocal page, y
        if page:
            pages.append(page)
        page = []
        y = 0

    while i < n:
        el = elements[i]

        if el.type == "Page Break":
            page.append(el)
            pages.append(page)
            page = []
            y = 0
            i += 1
            continue

        if el.type == "Scene Heading":
            h = _height(el)
            sb = _space_before(el) if page else 0
            next_h = 0
            if i + 1 < n and elements[i + 1].type != "Page Break":
                next_h = _height(elements[i + 1])
            if page and y + sb + h + next_h > PAGE_HEIGHT and next_h >= LINE_HEIGHT:
                close_page()
                sb = 0
            if page and y + sb + h > PAGE_HEIGHT:
                close_page()
                sb = 0
            page.append(el)
            y += sb + h
            i += 1
            continue

        if el.type == "Character":
            end = _is_dialogue_block(elements, i)
            block = elements[i:end]
            block_h = 0
            for b in block:
                block_h += _height(b)
            sb = _space_before(el) if page else 0

            if page and y + sb + block_h > PAGE_HEIGHT:
                # Try to split the dialogue block across the page boundary.
                overflow = y + sb + block_h - PAGE_HEIGHT
                if overflow >= LINE_HEIGHT * 4 and len(block) > 1:
                    first_h = _height(block[0]) + sb
                    if y + first_h + LINE_HEIGHT <= PAGE_HEIGHT:
                        # Character cue fits; split at first dialogue element.
                        page.append(block[0])
                        cue_y = y + first_h
                        remaining_lines = (PAGE_HEIGHT - cue_y) // LINE_HEIGHT
                        # Account for parentheticals before the dialogue.
                        k = 1
                        while k < len(block) and block[k].type == "Parenthetical":
                            page.append(block[k])
                            remaining_lines -= _height(block[k]) // LINE_HEIGHT
                            k += 1
                        if k < len(block) and remaining_lines >= 2:
                            pre_runs, post_runs = _split_dialogue_runs(
                                block[k], remaining_lines - 1)
                            if pre_runs:
                                pre = Element("Dialogue",
                                              _serialize_fragment(pre_runs))
                                pre._runs = pre_runs
                                page.append(pre)
                                page.append(Element("Character", "(MORE)"))
                                close_page()
                                cont = Element("Character", block[0].text + " (CONT'D)")
                                page.append(cont)
                                post = Element("Dialogue",
                                               _serialize_fragment(post_runs)
                                               if post_runs else "")
                                if post_runs:
                                    post._runs = post_runs
                                page.append(post)
                                y = _height(cont) + _height(post)
                                for rest in block[k + 1:]:
                                    page.append(rest)
                                    y += _height(rest)
                                i = end
                                continue
                        close_page()
                        for b in block:
                            page.append(b)
                            y += _height(b)
                        i = end
                        continue
                close_page()
                sb = 0
                for b in block:
                    page.append(b)
                    y += _height(b)
                i = end
                continue

            for b in block:
                page.append(b)
                y += _height(b)
            y += sb
            i = end
            continue

        h = _height(el)
        sb = _space_before(el) if page else 0
        if h > 0:
            if page and y + sb + h > PAGE_HEIGHT:
                close_page()
                sb = 0
            page.append(el)
            y += sb + h
        i += 1

    if page:
        pages.append(page)
    return pages


# ---------------------------------------------------------------------------
# Inline styling and HTML rendering (mirrors FNHTMLScript.m)
# ---------------------------------------------------------------------------

_STYLE_BOLD = 1
_STYLE_ITALIC = 2
_STYLE_UNDERLINE = 4


@dataclass(frozen=True)
class InlineRun:
    text: str
    bold: bool = False
    italic: bool = False
    underline: bool = False


def _is_punctuation(ch: str) -> bool:
    return not ch.isspace() and unicodedata.category(ch)[0] in ("P", "S")


def _delimiter_style(ch: str, width: int) -> int:
    if ch == "*":
        if width == 1:
            return _STYLE_ITALIC
        if width == 2:
            return _STYLE_BOLD
        if width == 3:
            return _STYLE_BOLD | _STYLE_ITALIC
    elif ch == "_" and width == 1:
        return _STYLE_UNDERLINE
    return 0


def inline_runs(text: str) -> List[InlineRun]:
    """Tokenize one line/element into styled visible runs."""
    chars: List[str] = []
    deleted: List[bool] = []
    spans: List[Tuple[int, int, int]] = []
    stack: List[Tuple[str, int, int, int]] = []  # char, width, style, start_atom
    n = len(text)
    i = 0

    def emit(ch: str) -> None:
        chars.append(ch)
        deleted.append(False)

    while i < n:
        ch = text[i]

        if ch == "\\":
            if i + 1 < n:
                escaped = text[i + 1]
                if escaped == "\n":
                    stack.clear()
                emit(escaped)
                i += 2
            else:
                emit(ch)
                i += 1
            continue

        if text.startswith("[[", i):
            close = text.find("]]", i + 2)
            if close != -1:
                i = close + 2
                continue
            emit("[")
            emit("[")
            i += 2
            continue

        if text.startswith("/*", i):
            close = text.find("*/", i + 2)
            if close != -1:
                i = close + 2
                continue
            emit("/")
            emit("*")
            i += 2
            continue

        if ch == "\n":
            stack.clear()
            emit(ch)
            i += 1
            continue

        if ch in ("*", "_"):
            j = i + 1
            while j < n and text[j] == ch:
                j += 1
            width = j - i
            style = _delimiter_style(ch, width)
            if style == 0:
                for _ in range(width):
                    emit(ch)
                i = j
                continue

            prev = text[i - 1] if i > 0 else " "
            nxt = text[j] if j < n else " "
            prev_ws = prev.isspace()
            next_ws = nxt.isspace()
            prev_punct = _is_punctuation(prev)
            next_punct = _is_punctuation(nxt)
            left = (not next_ws) and (
                (not next_punct) or prev_ws or prev_punct)
            right = (not prev_ws) and (
                (not prev_punct) or next_ws or next_punct)
            if ch == "*":
                can_open = left
                can_close = right
            else:
                can_open = left and ((not right) or prev_punct)
                can_close = right and ((not left) or next_punct)

            start_atom = len(chars)
            for _ in range(width):
                emit(ch)
            end_atom = len(chars)

            if can_close:
                match_idx = None
                for k in range(len(stack) - 1, -1, -1):
                    entry = stack[k]
                    if (entry[0] == ch and entry[1] == width
                            and start_atom > entry[3] + entry[1]):
                        match_idx = k
                        break
                if match_idx is not None:
                    opener = stack[match_idx]
                    spans.append((opener[3] + opener[1], start_atom,
                                  opener[2]))
                    for p in range(opener[3], opener[3] + opener[1]):
                        deleted[p] = True
                    for p in range(start_atom, end_atom):
                        deleted[p] = True
                    del stack[match_idx:]
                    i = j
                    continue

            if can_open:
                stack.append((ch, width, style, start_atom))
            i = j
            continue

        emit(ch)
        i += 1

    masks = [0] * len(chars)
    for start, end, style in spans:
        for pos in range(start, end):
            masks[pos] |= style

    runs: List[InlineRun] = []
    run_chars: List[str] = []
    run_style = 0
    started = False
    for pos, atom in enumerate(chars):
        if deleted[pos]:
            continue
        style = masks[pos]
        if started and style != run_style:
            runs.append(InlineRun(
                "".join(run_chars),
                bold=bool(run_style & _STYLE_BOLD),
                italic=bool(run_style & _STYLE_ITALIC),
                underline=bool(run_style & _STYLE_UNDERLINE),
            ))
            run_chars = []
        started = True
        run_style = style
        run_chars.append(atom)
    if started:
        runs.append(InlineRun(
            "".join(run_chars),
            bold=bool(run_style & _STYLE_BOLD),
            italic=bool(run_style & _STYLE_ITALIC),
            underline=bool(run_style & _STYLE_UNDERLINE),
        ))
    return runs


def visible_text(text: str) -> str:
    """Return the visible text of `text` with hidden spans removed."""
    return "".join(run.text for run in inline_runs(text))


def _runs_html(runs: List[InlineRun]) -> str:
    out: List[str] = []
    for run in runs:
        piece = html.escape(run.text, quote=False)
        if run.underline:
            piece = "<u>" + piece + "</u>"
        if run.italic:
            piece = "<em>" + piece + "</em>"
        if run.bold:
            piece = "<strong>" + piece + "</strong>"
        out.append(piece)
    return "".join(out)

def inline(text: str) -> str:
    """Convert inline Fountain styling to HTML."""
    return _runs_html(inline_runs(text))


def _class_for(element_type: str) -> str:
    return element_type.lower().replace(" ", "-")


def _element_html(element: Element) -> str:
    if element._runs is not None:
        body = _runs_html(element._runs)
    else:
        text = element.text
        if element.type == "Character":
            text = re.sub(r"^@", "", text)
        elif element.type == "Scene Heading":
            text = re.sub(r"^\.", "", text)
        elif element.type == "Lyrics":
            text = re.sub(r"^~", "", text)
        elif element.type == "Action":
            text = re.sub(r"^!", "", text)
        body = inline(text)
    body = body.replace("\n", "<br>")
    cls = _class_for(element.type)
    if element.centered:
        cls += " center"

    if element.type == "Scene Heading" and element.scene_number:
        body = (
            f"<span class='scene-number-left'>{html.escape(element.scene_number)}</span>"
            f"{body}"
            f"<span class='scene-number-right'>{html.escape(element.scene_number)}</span>"
        )
    return f"<p class='{cls}'>{body}</p>\n"


def render_title_page(title_page: Dict[str, List[str]]) -> str:
    if not title_page:
        return ""
    parts = ["<div id='script-title'>"]
    title = title_page.get("title") or ["Untitled"]
    parts.append("<p class='title'>%s</p>" % "<br>".join(
        inline(v) for v in title))
    credit = title_page.get("credit")
    authors = title_page.get("authors")
    if credit or authors:
        credit_values = credit or ["written by"]
        parts.append("<p class='credit'>%s</p>" % "<br>".join(
            inline(v) for v in credit_values))
        parts.append("<p class='authors'>%s</p>" % "<br>".join(
            inline(v) for v in (authors or ["Anonymous"])))
    for key, cls in (("source", "source"), ("draft date", "draft-date"),
                     ("contact", "contact"), ("notes", "notes")):
        if key in title_page:
            parts.append("<p class='%s'>%s</p>" % (cls, "<br>".join(
                inline(v) for v in title_page[key])))
    parts.append("</div>")
    return "".join(parts)


IGNORED_TYPES = ("Boneyard", "Comment", "Synopsis", "Section Heading")


def render_pages(script: Script, pages: Optional[List[List[Element]]] = None) -> str:
    """Render pages as HTML sections, mirroring FNHTMLScript.m."""
    if pages is None:
        pages = paginate(script.elements)
    out: List[str] = []
    title = render_title_page(script.title_page)
    if title:
        out.append("<section class='page title-page'>%s</section>" % title)

    dual_count = 0
    dialogue_types = ("Character", "Dialogue", "Parenthetical")

    for page_index, elements in enumerate(pages, 1):
        out.append("<section class='page' data-page='%d'>" % page_index)
        out.append("<p class='page-number'>%d.</p>" % page_index)
        for element in elements:
            if element.type in IGNORED_TYPES:
                continue
            if element.type == "Page Break":
                continue
            if element.type == "Character" and element.dual:
                dual_count += 1
                if dual_count == 1:
                    out.append("<div class='dual-dialogue'>")
                    out.append("<div class='dual-dialogue-left'>")
                elif dual_count == 2:
                    out.append("</div><div class='dual-dialogue-right'>")
            if dual_count >= 2 and element.type not in dialogue_types:
                dual_count = 0
                out.append("</div></div>")
            out.append(_element_html(element))
        if dual_count:
            out.append("</div></div>")
            dual_count = 0
        out.append("</section>")
    return "".join(out)


# ---------------------------------------------------------------------------
# Statistics and structural checks
# ---------------------------------------------------------------------------

SLUG_RE = re.compile(
    r"^(INT\.?/EXT\.?|I\.?/E\.?|INT|EXT|EST)[\.\-\s]+(.+)$", re.IGNORECASE)
TIME_RE = re.compile(
    r"(?:^|\s-\s)(DAY|NIGHT|MORNING|EVENING|AFTERNOON|DAWN|DUSK|SUNSET|SUNRISE|"
    r"CONTINUOUS|LATER|MOMENTS LATER|SAME TIME|FLASHBACK|PRESENT|FUTURE|"
    r"MAGIC HOUR|MIDNIGHT|NOON)\b", re.IGNORECASE)


def _clean_character(text: str) -> str:
    text = re.sub(r"^@", "", text).strip()
    text = re.sub(r"\s*\(.*?\)\s*", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def analyse(script: Script, pages: Optional[List[List[Element]]] = None) -> dict:
    if pages is None:
        pages = paginate(script.elements)
    elements = script.elements

    scenes = []
    characters: Dict[str, int] = {}
    locations: Dict[str, str] = {}
    outline = []
    findings = []

    current_scene = None
    for idx, el in enumerate(elements):
        if el.type in ("Section Heading", "Synopsis"):
            item = {
                "type": "section" if el.type == "Section Heading" else "synopsis",
                "text": el.text.strip(),
                "line": el.line,
            }
            if el.type == "Section Heading":
                item["depth"] = max(1, min(el.section_depth or 1, 4))
            outline.append(item)
        if el.type == "Scene Heading":
            heading = visible_text(el.text).strip()
            m = SLUG_RE.match(heading)
            prefix = m.group(1) if m else ""
            rest = m.group(2) if m else heading
            location = rest
            if " - " in rest:
                location = rest.split(" - ", 1)[0]
            time_of_day = ""
            tm = TIME_RE.search(rest)
            if tm:
                time_of_day = tm.group(1)
            norm_loc = re.sub(r"\s+", " ", location).strip()
            scenes.append({
                "number": el.scene_number,
                "heading": heading,
                "prefix": prefix.upper(),
                "location": norm_loc,
                "time": time_of_day.upper(),
                "line": el.line,
            })
            current_scene = len(scenes)
            if not m:
                findings.append({
                    "severity": "warning",
                    "code": "slug-format",
                    "line": el.line,
                    "message": "Scene heading does not start with INT/EXT/EST: %s" % heading,
                })
            if not time_of_day:
                findings.append({
                    "severity": "info",
                    "code": "slug-time",
                    "line": el.line,
                    "message": "Scene heading has no time of day: %s" % heading,
                })
            if norm_loc:
                key = norm_loc.upper()
                if key in locations and locations[key] != norm_loc:
                    findings.append({
                        "severity": "warning",
                        "code": "location-case",
                        "line": el.line,
                        "message": "Location spelled differently: %r vs %r" % (
                            norm_loc, locations[key]),
                    })
                else:
                    locations[key] = norm_loc
        elif el.type == "Character":
            name = _clean_character(visible_text(el.text))
            if name:
                characters[name] = characters.get(name, 0) + 1
        elif el.type == "Dialogue":
            if current_scene is None:
                findings.append({
                    "severity": "warning",
                    "code": "dialogue-before-scene",
                    "line": el.line,
                    "message": "Dialogue appears before the first scene heading",
                })

    seen = set()
    for scene in scenes:
        num = scene["number"]
        if not num:
            continue
        if num in seen:
            findings.append({
                "severity": "warning",
                "code": "duplicate-scene-number",
                "line": scene["line"],
                "message": "Duplicate scene number: %s" % num,
            })
        seen.add(num)

    if not scenes and any(e.type in ("Action", "Dialogue") for e in elements):
        findings.append({
            "severity": "warning",
            "code": "no-scenes",
            "line": 0,
            "message": "No scene headings found",
        })

    page_count = len(pages)
    return {
        "pages": page_count,
        "minutes": page_count,
        "scenes": scenes,
        "scene_count": len(scenes),
        "characters": [
            {"name": name, "lines": count}
            for name, count in sorted(characters.items(), key=lambda kv: (-kv[1], kv[0]))
        ],
        "locations": sorted(locations.values()),
        "outline": outline,
        "findings": findings,
    }


def to_html(text: str, title: str = "Screenplay") -> str:
    """Standalone print-ready HTML document."""
    script = parse(text)
    pages = paginate(script.elements)
    body = render_pages(script, pages)
    return HTML_TEMPLATE % {
        "title": html.escape(title),
        "body": body,
    }


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(title)s</title>
<style>
:root { --ink: #1b1b1b; --paper: #ffffff; --rule: #d8d8d8; }
* { box-sizing: border-box; }
body { margin: 0; background: #ececec; color: var(--ink);
  font: 12pt/1.0 "Courier Prime", "Courier New", Courier, monospace; }
.page { position: relative; width: 8.5in; min-height: 11in; margin: 24px auto;
  padding: 1in 1in 1in 1.5in; background: var(--paper);
  box-shadow: 0 1px 4px rgba(0,0,0,.18); }
.page p { margin: 0; white-space: pre-wrap; word-wrap: break-word; }
.page-number { position: absolute; top: .5in; right: 1in; font-size: 12pt; }
.scene-heading, .transition, .character, .centered { text-transform: uppercase; }
.scene-heading { font-weight: bold; margin-top: 24px; position: relative; }
.action { margin-top: 12px; }
.character { margin: 12px 0 0 2.4in; width: 2.6in; }
.dialogue { margin: 0 0 0 1.5in; width: 3.5in; }
.parenthetical { margin: 0 0 0 2.0in; width: 2.9in; }
.transition { text-align: right; margin-top: 12px; }
.center { text-align: center; }
.lyrics { font-style: italic; margin: 12px 0 0 1.5in; width: 3.5in; }
.scene-number-left { float: left; margin-left: -.6in; }
.scene-number-right { position: absolute; right: -.6in; top: 0; }
.dual-dialogue { overflow: hidden; display: flex; gap: .25in; }
.dual-dialogue-left, .dual-dialogue-right { width: 2.9in; }
.dual-dialogue .character { margin-left: .6in; width: auto; }
.dual-dialogue .dialogue { margin-left: 0; width: auto; }
.dual-dialogue .parenthetical { margin-left: .5in; width: auto; }
#script-title { padding-bottom: 48px; margin-bottom: 48px; }
#script-title p { text-align: center; margin: 12px 0; }
#script-title .title { text-decoration: underline; font-weight: bold;
  text-transform: uppercase; }
#script-title .notes { white-space: pre-line; padding-top: 24px; }
@media print {
  body { background: #fff; }
  .page { margin: 0; box-shadow: none; page-break-after: always; }
  .page:last-child { page-break-after: auto; }
}
@media (max-width: 700px) {
  .page { width: auto; min-height: 0; margin: 0; padding: 16px; }
  .character, .dialogue, .parenthetical, .lyrics { margin-left: 12%%; width: auto; }
  .dual-dialogue { display: block; }
  .dual-dialogue-left, .dual-dialogue-right { width: auto; }
}
</style>
</head>
<body>
%(body)s
</body>
</html>
"""


if __name__ == "__main__":
    import sys
    src = sys.stdin.read() if len(sys.argv) < 2 else open(sys.argv[1], encoding="utf-8").read()
    print(to_html(src))

"""Final Draft (.fdx) export for Fountain scripts.

The FDX layout follows the convention used by screenplain (MIT, Martin
Vilcans): <Paragraph Type="..."> with <Text> children, dual dialogue wrapped
in <DualDialogue>, and a <TitlePage> block when the script has one.
"""

from __future__ import annotations

import re
from typing import List, Optional, Tuple
from xml.sax.saxutils import escape, quoteattr

from fountain import Element, Script

# Element type -> Final Draft paragraph type
PARAGRAPH_TYPES = {
    "Scene Heading": "Scene Heading",
    "Action": "Action",
    "Character": "Character",
    "Dialogue": "Dialogue",
    "Parenthetical": "Parenthetical",
    "Transition": "Transition",
    "Lyrics": "Lyrics",
}

STYLE_PATTERNS = [
    (re.compile(r"\*\*\*(.+?)\*\*\*"), "Bold+Italic"),
    (re.compile(r"\*\*(.+?)\*\*"), "Bold"),
    (re.compile(r"(?<!\\)\*(.+?)\*"), "Italic"),
    (re.compile(r"_(.+?)_"), "Underline"),
]

TITLE_PAGE_FIELDS = [
    ("title", "Title"),
    ("credit", "Credit"),
    ("authors", "Author"),
    ("source", "Source"),
    ("draft date", "Draft date"),
    ("contact", "Contact"),
    ("notes", "Notes"),
]


def _styled_segments(text: str) -> List[Tuple[str, Optional[str]]]:
    """Split Fountain inline markup into (text, fdx style) runs."""
    segments: List[Tuple[str, Optional[str]]] = []
    pos = 0
    while pos < len(text):
        earliest = None
        for pattern, style in STYLE_PATTERNS:
            m = pattern.search(text, pos)
            if m and (earliest is None or m.start() < earliest[0]):
                earliest = (m.start(), m.end(), m.group(1), style)
        if earliest is None:
            segments.append((text[pos:], None))
            break
        start, end, inner, style = earliest
        if start > pos:
            segments.append((text[pos:start], None))
        segments.append((inner, style))
        pos = end
    return [s for s in segments if s[0]]


def _text_nodes(text: str, indent: str = "      ") -> List[str]:
    """Emit one <Text> per line, with a trailing newline between lines."""
    lines = text.split("\n")
    out: List[str] = []
    for index, line in enumerate(lines):
        suffix = "\n" if index < len(lines) - 1 else ""
        segments = _styled_segments(line)
        if not segments:
            segments = [("", None)]
        for seg_index, (value, style) in enumerate(segments):
            tail = suffix if seg_index == len(segments) - 1 else ""
            value = value + tail
            if style:
                out.append("%s<Text Style=%s>%s</Text>" % (
                    indent, quoteattr(style), escape(value)))
            else:
                out.append("%s<Text>%s</Text>" % (indent, escape(value)))
    return out


def _paragraph(element: Element, indent: str = "    ") -> str:
    ptype = PARAGRAPH_TYPES.get(element.type, "Action")
    attrs = ["Type=%s" % quoteattr(ptype)]
    if element.type == "Scene Heading" and element.scene_number:
        attrs.append("Number=%s" % quoteattr(element.scene_number))
    if element.centered:
        attrs.append("Alignment=\"Center\"")
    text = element.text
    if element.type == "Character":
        text = re.sub(r"^@", "", text)
    elif element.type == "Scene Heading":
        text = re.sub(r"^\.", "", text)
    elif element.type == "Action":
        text = re.sub(r"^!", "", text)
    elif element.type == "Lyrics":
        text = re.sub(r"^~", "", text)
    body = "\n".join(_text_nodes(text, indent + "  "))
    return "%s<Paragraph %s>\n%s\n%s</Paragraph>" % (
        indent, " ".join(attrs), body, indent)


def _dialogue_paragraphs(elements: List[Element], indent: str) -> List[str]:
    return [_paragraph(e, indent) for e in elements]


def _content(elements: List[Element]) -> List[str]:
    out: List[str] = []
    i = 0
    n = len(elements)
    while i < n:
        el = elements[i]

        if el.type in ("Page Break", "Boneyard", "Comment", "Synopsis",
                       "Section Heading"):
            i += 1
            continue

        if el.type == "Character" and el.dual:
            # Collect the first dialogue block (left) and the second (right).
            blocks: List[List[Element]] = []
            while i < n and elements[i].type == "Character" and elements[i].dual:
                j = i + 1
                while j < n and elements[j].type in ("Dialogue", "Parenthetical"):
                    j += 1
                blocks.append(elements[i:j])
                i = j
                if len(blocks) == 2:
                    break
            if len(blocks) == 2:
                out.append("    <Paragraph>")
                out.append("      <DualDialogue>")
                out.extend(_dialogue_paragraphs(blocks[0], "        "))
                out.extend(_dialogue_paragraphs(blocks[1], "        "))
                out.append("      </DualDialogue>")
                out.append("    </Paragraph>")
            else:
                for block in blocks:
                    out.extend(_dialogue_paragraphs(block, "    "))
            continue

        out.append(_paragraph(el))
        i += 1
    return out


def _title_page(title_page: dict) -> List[str]:
    if not title_page:
        return []
    out = ["  <TitlePage>", "    <Content>"]
    for key, fdx_type in TITLE_PAGE_FIELDS:
        for value in title_page.get(key, []):
            out.append("      <Paragraph Type=%s>" % quoteattr(fdx_type))
            out.append("        <Text>%s</Text>" % escape(value))
            out.append("      </Paragraph>")
    out.append("    </Content>")
    out.append("  </TitlePage>")
    return out


def to_fdx(script: Script) -> str:
    """Render a parsed Script as a Final Draft XML document."""
    out = [
        '<?xml version="1.0" encoding="UTF-8" standalone="no" ?>',
        '<FinalDraft DocumentType="Script" Template="No" Version="1">',
    ]
    out.extend(_title_page(script.title_page))
    out.append("  <Content>")
    out.extend(_content(script.elements))
    out.append("  </Content>")
    out.append("</FinalDraft>")
    return "\n".join(out) + "\n"

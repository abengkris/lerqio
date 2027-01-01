import unittest
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

import fdx
import fountain

FIXTURES = Path(__file__).parent / "fixtures"


def load(name):
    return (FIXTURES / ("%s.fountain" % name)).read_text(encoding="utf-8")


class FdxTests(unittest.TestCase):
    def test_well_formed_and_root(self):
        out = fdx.to_fdx(fountain.parse(load("Simple")))
        root = ET.fromstring(out)
        self.assertEqual(root.tag, "FinalDraft")
        self.assertEqual(root.attrib["DocumentType"], "Script")
        self.assertIsNotNone(root.find("Content"))

    def test_paragraph_types(self):
        root = ET.fromstring(fdx.to_fdx(fountain.parse(load("Dialogue"))))
        types = [p.attrib.get("Type") for p in root.findall("Content/Paragraph")]
        self.assertIn("Character", types)
        self.assertIn("Dialogue", types)
        self.assertIn("Parenthetical", types)
        self.assertEqual(types[0], "Character")

    def test_scene_heading_and_number(self):
        root = ET.fromstring(fdx.to_fdx(fountain.parse(load("SceneNumbers"))))
        paras = root.findall("Content/Paragraph")
        self.assertEqual(paras[0].attrib["Type"], "Scene Heading")
        self.assertEqual(paras[0].attrib["Number"], "1")
        self.assertEqual(paras[0].find("Text").text, "INT. HOUSE - DAY")

    def test_dual_dialogue(self):
        root = ET.fromstring(fdx.to_fdx(fountain.parse(load("DualDialogue"))))
        dual = root.find("Content/Paragraph/DualDialogue")
        self.assertIsNotNone(dual)
        inner = dual.findall("Paragraph")
        self.assertEqual([p.attrib["Type"] for p in inner],
                         ["Character", "Dialogue", "Character", "Dialogue"])
        self.assertEqual(inner[0].find("Text").text, "ADAM")
        self.assertEqual(inner[2].find("Text").text, "EVE")

    def test_centered_action(self):
        root = ET.fromstring(fdx.to_fdx(fountain.parse(load("CenteredText"))))
        first = root.find("Content/Paragraph")
        self.assertEqual(first.attrib["Type"], "Action")
        self.assertEqual(first.attrib["Alignment"], "Center")

    def test_title_page(self):
        root = ET.fromstring(fdx.to_fdx(fountain.parse(load("Simple"))))
        tp = root.find("TitlePage/Content")
        types = [p.attrib["Type"] for p in tp.findall("Paragraph")]
        self.assertIn("Title", types)
        self.assertIn("Author", types)
        self.assertEqual(tp.findall("Paragraph")[0].find("Text").text,
                         "A Simple Script")

    def test_inline_styles(self):
        src = "INT. ROOM - DAY\n\n**Bold** and *italic* and _under_.\n"
        root = ET.fromstring(fdx.to_fdx(fountain.parse(src)))
        texts = root.findall("Content/Paragraph/Text")
        styles = {t.text: t.attrib.get("Style") for t in texts}
        self.assertEqual(styles.get("Bold"), "Bold")
        self.assertEqual(styles.get("italic"), "Italic")
        self.assertEqual(styles.get("under"), "Underline")

    def test_ignored_elements_skipped(self):
        root = ET.fromstring(fdx.to_fdx(fountain.parse(load("Simple"))))
        all_text = " ".join(t.text or "" for t in root.iter("Text"))
        self.assertNotIn("This text is in the boneyard", all_text)
        self.assertNotIn("This is the first act", all_text)

    def test_xml_escaping(self):
        src = "INT. ROOM - DAY\n\nHe said \"hi\" & <left>.\n"
        out = fdx.to_fdx(fountain.parse(src))
        root = ET.fromstring(out)
        paras = root.findall("Content/Paragraph")
        action = [p for p in paras if p.attrib["Type"] == "Action"][0]
        text = action.find("Text").text
        self.assertIn("<left>", text)

    def test_big_fish_is_well_formed(self):
        out = fdx.to_fdx(fountain.parse(load("Big Fish")))
        root = ET.fromstring(out)
        self.assertGreater(len(root.findall("Content/Paragraph")), 100)


class FdxInlineTests(unittest.TestCase):
    def _action_runs(self, body):
        src = "INT. ROOM - DAY\n\n%s\n" % body
        root = ET.fromstring(fdx.to_fdx(fountain.parse(src)))
        actions = [p for p in root.findall("Content/Paragraph")
                   if p.attrib.get("Type") == "Action"]
        self.assertEqual(len(actions), 1)
        return [(t.text or "", t.attrib.get("Style"))
                for t in actions[0].findall("Text")]

    def test_basic_and_combined_styles(self):
        cases = (
            ("plain text", [("plain text", None)]),
            ("*italic*", [("italic", "Italic")]),
            ("**bold**", [("bold", "Bold")]),
            ("_under_", [("under", "Underline")]),
            ("***both***", [("both", "Bold+Italic")]),
            (
                "**bold _under_**",
                [("bold ", "Bold"), ("under", "Bold+Underline")],
            ),
            (
                "*italic _under_*",
                [("italic ", "Italic"), ("under", "Italic+Underline")],
            ),
            (
                "_***all***_",
                [("all", "Bold+Italic+Underline")],
            ),
        )
        for source, expected in cases:
            with self.subTest(source=source):
                self.assertEqual(self._action_runs(source), expected)

    def test_style_name_order(self):
        self.assertIsNone(fdx._style_name(False, False, False))
        self.assertEqual(fdx._style_name(True, False, False), "Bold")
        self.assertEqual(fdx._style_name(False, True, False), "Italic")
        self.assertEqual(fdx._style_name(False, False, True), "Underline")
        self.assertEqual(fdx._style_name(True, True, False), "Bold+Italic")
        self.assertEqual(fdx._style_name(True, False, True), "Bold+Underline")
        self.assertEqual(fdx._style_name(False, True, True),
                         "Italic+Underline")
        self.assertEqual(fdx._style_name(True, True, True),
                         "Bold+Italic+Underline")

    def test_nested_formatting_and_adjacent_runs(self):
        cases = (
            (
                "**bold *bold italic* bold**",
                [
                    ("bold ", "Bold"),
                    ("bold italic", "Bold+Italic"),
                    (" bold", "Bold"),
                ],
            ),
            (
                "*italic **bold italic** italic*",
                [
                    ("italic ", "Italic"),
                    ("bold italic", "Bold+Italic"),
                    (" italic", "Italic"),
                ],
            ),
            (
                "_under **bold** and ***all***_",
                [
                    ("under ", "Underline"),
                    ("bold", "Bold+Underline"),
                    (" and ", "Underline"),
                    ("all", "Bold+Italic+Underline"),
                ],
            ),
            (
                "**a *b* c** then *d **e** f*",
                [
                    ("a ", "Bold"),
                    ("b", "Bold+Italic"),
                    (" c", "Bold"),
                    (" then ", None),
                    ("d ", "Italic"),
                    ("e", "Bold+Italic"),
                    (" f", "Italic"),
                ],
            ),
            (
                "**bold**_under_*italic*",
                [
                    ("bold", "Bold"),
                    ("under", "Underline"),
                    ("italic", "Italic"),
                ],
            ),
        )
        for source, expected in cases:
            with self.subTest(source=source):
                self.assertEqual(self._action_runs(source), expected)

    def test_escaped_and_xml_sensitive_text(self):
        cases = (
            (r"\*literal\*", "*literal*"),
            (r"\_literal\_", "_literal_"),
            (r"\*\*\*", "***"),
            ('He said "hi" & <left> > \'x\'.',
             'He said "hi" & <left> > \'x\'.'),
            (r"**\*a\* & <b>**", "*a* & <b>"),
            ("&amp;", "&amp;"),
        )
        for source, expected_text in cases:
            with self.subTest(source=source):
                src = "INT. ROOM - DAY\n\n%s\n" % source
                out = fdx.to_fdx(fountain.parse(src))
                root = ET.fromstring(out)
                action = [p for p in root.findall("Content/Paragraph")
                          if p.attrib.get("Type") == "Action"][0]
                text = "".join(t.text or "" for t in action.findall("Text"))
                self.assertEqual(text, expected_text)
                self.assertNotIn("<strong>", out)
                self.assertNotIn("<em>", out)
        styled = self._action_runs(r"**\*a\* & <b>**")
        self.assertEqual(styled, [("*a* & <b>", "Bold")])

    def test_hidden_notes_and_boneyards_removed(self):
        cases = (
            ("A [[note]] B", [("A  B", None)]),
            ("A [[multi\nline]] B", [("A  B", None)]),
            ("A /* hidden */ B", [("A  B", None)]),
            ("A /* multi\nline */ B", [("A  B", None)]),
            (
                "Before [[note]] middle /* boneyard */ after.",
                [("Before  middle  after.", None)],
            ),
            (
                "A [[*x*]] B /* **z** */ C",
                [("A  B  C", None)],
            ),
        )
        for source, expected in cases:
            with self.subTest(source=source):
                src = "INT. ROOM - DAY\n\n%s\n" % source
                out = fdx.to_fdx(fountain.parse(src))
                root = ET.fromstring(out)
                self.assertEqual(self._action_runs(source), expected)
                for hidden in ("note", "hidden", "multi", "boneyard",
                               "line", "x*", "**z**"):
                    self.assertNotIn(hidden, " ".join(
                        t.text or "" for t in root.iter("Text")))
                ET.fromstring(out)

    def test_block_boneyard_removed(self):
        src = (
            "INT. ROOM - DAY\n\n"
            "/*\n"
            "hidden block boneyard\n"
            "*/\n\n"
            "Visible *action*.\n"
        )
        out = fdx.to_fdx(fountain.parse(src))
        root = ET.fromstring(out)
        all_text = " ".join(t.text or "" for t in root.iter("Text"))
        self.assertNotIn("hidden block", all_text)
        action = [p for p in root.findall("Content/Paragraph")
                  if p.attrib.get("Type") == "Action"][0]
        self.assertEqual(
            [(t.attrib.get("Style"), t.text) for t in action.findall("Text")],
            [(None, "Visible "), ("Italic", "action"), (None, ".")],
        )

    def test_unterminated_hidden_spans_follow_tokenizer(self):
        cases = (
            ("A [[unclosed B", [("A [[unclosed B", None)]),
            ("A /* unclosed B", [("A /* unclosed B", None)]),
            ("A */ B", [("A */ B", None)]),
        )
        for source, expected in cases:
            with self.subTest(source=source):
                self.assertEqual(self._action_runs(source), expected)
        self.assertEqual(
            self._action_runs("A [[unclosed *x*"),
            [("A [[unclosed ", None), ("x", "Italic")],
        )
        self.assertEqual(
            fdx.to_fdx(fountain.parse(
                "INT. ROOM - DAY\n\nA [[unclosed B\n")).count("[["),
            1,
        )

    def test_whitespace_and_newlines(self):
        self.assertEqual(self._action_runs("A  B   C"), [("A  B   C", None)])
        self.assertEqual(self._action_runs("  spaced  "),
                         [("  spaced  ", None)])
        self.assertEqual(self._action_runs("A [[note]] B"),
                         [("A  B", None)])
        self.assertEqual(
            self._action_runs("Line one\nLine two"),
            [("Line one\n", None), ("Line two", None)],
        )
        self.assertEqual(
            self._action_runs("*a*\n**b** _c_"),
            [("a\n", "Italic"), ("b", "Bold"), (" ", None),
             ("c", "Underline")],
        )
        self.assertEqual(
            self._action_runs("**a\nb**"),
            [("**a\n", None), ("b**", None)],
        )

    def test_empty_line_emits_empty_text_node(self):
        self.assertEqual(fdx._text_nodes("a\n\nb"),
                         [
                             "      <Text>a\n</Text>",
                             "      <Text>\n</Text>",
                             "      <Text>b</Text>",
                         ])
        self.assertEqual(fdx._text_nodes(""), ["      <Text></Text>"])


class _HtmlActionExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.in_action = False
        self.depth = 0
        self.styles = []
        self.chars = []

    def _style(self):
        names = []
        if "strong" in self.styles:
            names.append("Bold")
        if "em" in self.styles:
            names.append("Italic")
        if "u" in self.styles:
            names.append("Underline")
        return "+".join(names) or None

    def handle_starttag(self, tag, attrs):
        if self.in_action:
            if tag == "p":
                self.depth += 1
            elif tag == "br":
                self.chars.append(("\n", None))
            elif tag in ("strong", "em", "u"):
                self.styles.append(tag)
            return
        if tag == "p" and "action" in dict(attrs).get("class", "").split():
            self.in_action = True
            self.depth = 1

    def handle_endtag(self, tag):
        if not self.in_action:
            return
        if tag == "p":
            self.depth -= 1
            if self.depth == 0:
                self.in_action = False
                self.styles = []
        elif tag in ("strong", "em", "u"):
            for index in range(len(self.styles) - 1, -1, -1):
                if self.styles[index] == tag:
                    del self.styles[index]
                    break

    def handle_data(self, data):
        if self.in_action:
            style = self._style()
            for ch in data:
                self.chars.append((ch, None if ch == "\n" else style))


def _style_from_flags(run):
    names = []
    if run.bold:
        names.append("Bold")
    if run.italic:
        names.append("Italic")
    if run.underline:
        names.append("Underline")
    return "+".join(names) or None


def _expected_chars(source):
    chars = []
    for run in fountain.inline_runs(source):
        style = _style_from_flags(run)
        for ch in run.text:
            chars.append((ch, None if ch == "\n" else style))
    return chars


def _fdx_action_chars(root):
    action = [p for p in root.findall("Content/Paragraph")
              if p.attrib.get("Type") == "Action"][0]
    chars = []
    for node in action.findall("Text"):
        style = node.attrib.get("Style")
        for ch in node.text or "":
            chars.append((ch, None if ch == "\n" else style))
    return chars


class FdxHtmlParityTests(unittest.TestCase):
    SOURCES = (
        "**bold *italic* bold** and _under_",
        "A [[note]] B /* hidden */ C",
        "Before [[*secret*]] middle /* **drop** */ after.",
        r'\*literal\* and \_under\_ & <tag> "quoted"',
        "_**BRICK & STEEL**_",
        "*a*\n**b** _c_",
        "*a\nb* literal",
        "***all*** _***triple***_",
    )

    def test_html_and_fdx_follow_tokenizer_semantics(self):
        for source in self.SOURCES:
            with self.subTest(source=source):
                script = fountain.parse("INT. ROOM - DAY\n\n%s\n" % source)
                self.assertEqual(script.elements[1].type, "Action")
                self.assertEqual(script.elements[1].text, source)
                expected = _expected_chars(source)
                self.assertEqual("".join(ch for ch, _ in expected),
                                 fountain.visible_text(source))

                html_out = fountain.render_pages(script)
                extractor = _HtmlActionExtractor()
                extractor.feed(html_out)
                extractor.close()
                self.assertEqual(extractor.chars, expected)

                fdx_out = fdx.to_fdx(script)
                root = ET.fromstring(fdx_out)
                self.assertEqual(_fdx_action_chars(root), expected)

    def test_hidden_content_absent_from_both_renderers(self):
        source = "Before [[secret note]] middle /* secret boneyard */ after."
        script = fountain.parse("INT. ROOM - DAY\n\n%s\n" % source)
        html_out = fountain.render_pages(script)
        fdx_out = fdx.to_fdx(script)
        self.assertNotIn("secret", html_out)
        self.assertNotIn("secret", fdx_out)
        self.assertEqual(
            "".join(t.text or "" for t in ET.fromstring(fdx_out).iter("Text")),
            "INT. ROOM - DAY" + "Before  middle  after.",
        )

    def test_html_escaping_and_fdx_entities_match(self):
        source = "**a & <b> \"q\" 'p'**"
        script = fountain.parse("INT. ROOM - DAY\n\n%s\n" % source)
        html_out = fountain.render_pages(script)
        fdx_out = fdx.to_fdx(script)
        self.assertIn("&amp;", html_out)
        self.assertIn("&lt;b&gt;", html_out)
        self.assertNotIn("<b>", html_out)
        root = ET.fromstring(fdx_out)
        action = [p for p in root.findall("Content/Paragraph")
                  if p.attrib.get("Type") == "Action"][0]
        node = action.find("Text")
        self.assertEqual(node.text, 'a & <b> "q" \'p\'')
        self.assertEqual(node.attrib.get("Style"), "Bold")
        extractor = _HtmlActionExtractor()
        extractor.feed(html_out)
        extractor.close()
        self.assertEqual(extractor.chars, _expected_chars(source))
        self.assertEqual(_fdx_action_chars(root), _expected_chars(source))

    def test_no_legacy_scanner_remains(self):
        self.assertFalse(hasattr(fdx, "STYLE_PATTERNS"))
        self.assertFalse(hasattr(fdx, "_styled_segments"))


class FdxTitlePageInlineTests(unittest.TestCase):
    def _paras(self, title_page):
        out = "\n".join(
            ['<?xml version="1.0" encoding="UTF-8" standalone="no" ?>',
             '<FinalDraft DocumentType="Script" Template="No" Version="1">']
            + fdx._title_page(title_page)
            + ["</FinalDraft>"])
        root = ET.fromstring(out)
        return [
            (p.attrib["Type"],
             [(t.attrib.get("Style"), t.text) for t in p.findall("Text")])
            for p in root.findall("TitlePage/Content/Paragraph")
        ]

    def test_plain_value(self):
        self.assertEqual(self._paras({"title": ["Plain"]}),
                         [("Title", [(None, "Plain")])])

    def test_basic_styles(self):
        self.assertEqual(
            self._paras({"title": ["**Bold** *it* _u_"]}),
            [("Title", [("Bold", "Bold"), (None, " "),
                        ("Italic", "it"), (None, " "),
                        ("Underline", "u")])],
        )

    def test_combined_style(self):
        self.assertEqual(self._paras({"title": ["***all***"]}),
                         [("Title", [("Bold+Italic", "all")])])
        self.assertEqual(
            self._paras({"title": ["***x*** _***y***_"]}),
            [("Title", [("Bold+Italic", "x"), (None, " "),
                        ("Bold+Italic+Underline", "y")])],
        )

    def test_all_fields_order(self):
        tp = {"title": ["T"], "credit": ["C"], "authors": ["A"],
              "source": ["S"], "draft date": ["D"], "contact": ["K"],
              "notes": ["N"]}
        self.assertEqual([t for t, _ in self._paras(tp)],
                         ["Title", "Credit", "Author", "Source",
                          "Draft date", "Contact", "Notes"])

    def test_escaping_single_time(self):
        self.assertEqual(
            self._paras({"authors": ['A & B <co> "q"']}),
            [("Author", [(None, 'A & B <co> "q"')])],
        )

    def test_hidden_content_removed(self):
        self.assertEqual(
            self._paras({"title": ["A [[note]] B /* b */ C"]}),
            [("Title", [(None, "A  B  C")])],
        )
        self.assertEqual(
            self._paras({"title": ["A [[multi\nline]] B"]}),
            [("Title", [(None, "A  B")])],
        )

    def test_escaped_delimiters_literal(self):
        self.assertEqual(
            self._paras({"title": [r"\*lit\* \_u\_"]}),
            [("Title", [(None, "*lit* _u_")])],
        )

    def test_whitespace_preserved(self):
        self.assertEqual(
            self._paras({"title": ["  A  B  "]}),
            [("Title", [(None, "  A  B  ")])],
        )

    def test_empty_visible_content(self):
        self.assertEqual(
            self._paras({"title": ["[[only note]]"]}),
            [("Title", [(None, None)])],
        )

    def test_full_document_integration(self):
        src = ("Title: **Big *Film* End**\nAuthor: A & B\n\n"
               "INT. ROOM - DAY\n\nAction.\n")
        out = fdx.to_fdx(fountain.parse(src))
        root = ET.fromstring(out)
        title = root.find("TitlePage/Content/Paragraph")
        self.assertEqual(title.attrib["Type"], "Title")
        self.assertEqual(
            [(t.attrib.get("Style"), t.text) for t in title.findall("Text")],
            [("Bold", "Big "), ("Bold+Italic", "Film"),
             ("Bold", " End")],
        )
        self.assertIsNotNone(root.find("Content"))


class _HtmlTitleParagraphExtractor(HTMLParser):
    def __init__(self, cls):
        super().__init__(convert_charrefs=True)
        self.cls = cls
        self.in_target = False
        self.depth = 0
        self.styles = []
        self.chars = []

    def _style(self):
        names = []
        if "strong" in self.styles:
            names.append("Bold")
        if "em" in self.styles:
            names.append("Italic")
        if "u" in self.styles:
            names.append("Underline")
        return "+".join(names) or None

    def handle_starttag(self, tag, attrs):
        if self.in_target:
            if tag == "p":
                self.depth += 1
            elif tag == "br":
                self.chars.append(("\n", None))
            elif tag in ("strong", "em", "u"):
                self.styles.append(tag)
            return
        if tag == "p" and self.cls in dict(attrs).get("class", "").split():
            self.in_target = True
            self.depth = 1

    def handle_endtag(self, tag):
        if not self.in_target:
            return
        if tag == "p":
            self.depth -= 1
            if self.depth == 0:
                self.in_target = False
                self.styles = []
        elif tag in ("strong", "em", "u"):
            for index in range(len(self.styles) - 1, -1, -1):
                if self.styles[index] == tag:
                    del self.styles[index]
                    break

    def handle_data(self, data):
        if self.in_target:
            style = self._style()
            for ch in data:
                self.chars.append((ch, None if ch == "\n" else style))


def _fdx_title_para_chars(title_page, fdx_type):
    out = "\n".join(
        ['<?xml version="1.0" encoding="UTF-8" standalone="no" ?>',
         '<FinalDraft DocumentType="Script" Template="No" Version="1">']
        + fdx._title_page(title_page) + ["</FinalDraft>"])
    root = ET.fromstring(out)
    para = next(p for p in root.findall("TitlePage/Content/Paragraph")
                if p.attrib["Type"] == fdx_type)
    chars = []
    for node in para.findall("Text"):
        style = node.attrib.get("Style")
        for ch in node.text or "":
            chars.append((ch, None if ch == "\n" else style))
    return chars


class FdxTitlePageParityTests(unittest.TestCase):
    SOURCES = (
        "**Bold *italic* bold** and _under_",
        "A [[note]] B /* hidden */ C",
        r'\*literal\* and \_under\_ & <tag> "quoted"',
        "***all*** _***triple***_",
        "  spaced  ",
    )

    def test_html_and_fdx_title_parity(self):
        for source in self.SOURCES:
            with self.subTest(source=source):
                title_page = {"title": [source]}
                expected = _expected_chars(source)
                self.assertEqual("".join(c for c, _ in expected),
                                 fountain.visible_text(source))
                html_out = fountain.render_title_page(title_page)
                extractor = _HtmlTitleParagraphExtractor("title")
                extractor.feed(html_out)
                extractor.close()
                self.assertEqual(extractor.chars, expected)
                self.assertEqual(
                    _fdx_title_para_chars(title_page, "Title"), expected)

    def test_hidden_content_absent_from_both_renderers(self):
        title_page = {
            "title": ["Before [[secret]] middle /* boneyard */ after"]}
        html_out = fountain.render_title_page(title_page)
        fdx_out = "\n".join(
            ['<?xml version="1.0" encoding="UTF-8" standalone="no" ?>',
             '<FinalDraft DocumentType="Script" Template="No" Version="1">']
            + fdx._title_page(title_page) + ["</FinalDraft>"])
        self.assertNotIn("secret", html_out)
        self.assertNotIn("boneyard", html_out)
        self.assertNotIn("secret", fdx_out)
        self.assertNotIn("boneyard", fdx_out)
        ET.fromstring(fdx_out)


if __name__ == "__main__":
    unittest.main()

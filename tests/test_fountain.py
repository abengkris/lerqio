"""Parser, paginator and renderer tests for fountain.py.

Fixture files under tests/fixtures/ come from the MIT-licensed reference
implementation (nyousefi/Fountain) and are used to verify ported behaviour.
"""

import html.parser
import unittest
from pathlib import Path

import fountain

FIXTURES = Path(__file__).parent / "fixtures"


def load(name):
    return (FIXTURES / ("%s.fountain" % name)).read_text(encoding="utf-8")


def types(name):
    return [e.type for e in fountain.parse(load(name)).elements]


class TitlePageTests(unittest.TestCase):
    def test_simple_title_page(self):
        s = fountain.parse(load("Simple"))
        self.assertEqual(s.title_page["title"], ["A Simple Script"])
        self.assertEqual(s.title_page["authors"], ["Nima Yousefi"])
        self.assertEqual(s.title_page["draft date"], ["2/1/2012"])

    def test_body_without_title_page(self):
        s = fountain.parse("FADE IN:\n\nINT. ROOM - DAY\n")
        self.assertEqual(s.title_page, {})

    def test_multiline_title_page_value(self):
        src = "Title:\n  My Film\nAuthor: Jane\n\nINT. ROOM - DAY\n"
        s = fountain.parse(src)
        self.assertEqual(s.title_page["title"], ["My Film"])
        self.assertEqual(s.title_page["authors"], ["Jane"])


class ElementTests(unittest.TestCase):
    def test_simple_sequence(self):
        t = types("Simple")
        self.assertEqual(t[0], "Action")            # FADE IN:
        self.assertEqual(t[1], "Scene Heading")
        self.assertEqual(t[2], "Action")
        self.assertEqual(t[3], "Character")
        self.assertEqual(t[4], "Parenthetical")
        self.assertEqual(t[5], "Dialogue")
        self.assertIn("Page Break", t)
        self.assertIn("Transition", t)
        self.assertIn("Comment", t)
        self.assertIn("Synopsis", t)
        self.assertIn("Boneyard", t)
        self.assertIn("Section Heading", t)

    def test_forced_scene_heading(self):
        s = fountain.parse(load("Simple"))
        forced = [e for e in s.elements if e.type == "Scene Heading"
                  and e.text == "FORCED SCENE HEADING"]
        self.assertEqual(len(forced), 1)

    def test_centered_text(self):
        s = fountain.parse(load("CenteredText"))
        self.assertEqual([e.type for e in s.elements],
                         ["Action", "Transition", "Action", "Action"])
        self.assertTrue(s.elements[0].centered)
        self.assertEqual(s.elements[0].text, "Centered")
        self.assertFalse(s.elements[1].centered)
        self.assertEqual(s.elements[1].text, "Not centered")

    def test_dialogue_cues(self):
        s = fountain.parse(load("Dialogue"))
        chars = [e for e in s.elements if e.type == "Character"]
        self.assertEqual(len(chars), 13)
        self.assertEqual(chars[0].text, "ADAM")
        self.assertEqual(chars[1].text, "EVE (O.S.)")
        self.assertEqual(chars[4].text, "EVE (cont'd)")
        self.assertEqual(chars[9].text, "R2D2")
        self.assertEqual(chars[10].text, "23 (O.S.)")

    def test_dual_dialogue(self):
        s = fountain.parse(load("DualDialogue"))
        self.assertEqual([e.type for e in s.elements],
                         ["Character", "Dialogue", "Character", "Dialogue"])
        self.assertTrue(s.elements[0].dual)
        self.assertTrue(s.elements[2].dual)
        self.assertEqual(s.elements[2].text, "EVE")

    def test_parenthetical_and_multiline_dialogue(self):
        s = fountain.parse(load("Dialogue"))
        self.assertIn("(nervous)", [e.text for e in s.elements
                                    if e.type == "Parenthetical"])
        long = [e for e in s.elements
                if e.type == "Dialogue" and e.text.startswith("That's great")]
        self.assertEqual(len(long), 1)
        self.assertIn("\n", long[0].text)

    def test_forced_elements(self):
        s = fountain.parse(load("ForcedElements"))
        self.assertEqual(s.elements[0].type, "Action")
        self.assertEqual(s.elements[0].text, "!BANG\nBANG\nBANG")
        self.assertEqual(s.elements[1].type, "Character")
        self.assertEqual(s.elements[1].text, "@McDUCK")
        self.assertEqual([e.type for e in s.elements[4:]],
                         ["Lyrics", "Lyrics"])

    def test_scene_headers(self):
        t = types("SceneHeaders")
        # All standard variants are scene headings.
        for i in range(14):
            self.assertEqual(t[i], "Scene Heading", "index %d" % i)
        self.assertEqual(t[14], "Scene Heading")    # forced .KITCHEN
        self.assertEqual(t[15], "Action")           # ... not a header
        self.assertEqual(t[16], "Action")           # unseparated lines merge
        self.assertEqual(t[17], "Action")           # ESTABLISHING
        self.assertEqual(t[18], "Scene Heading")    # lowercase

    def test_scene_numbers(self):
        s = fountain.parse(load("SceneNumbers"))
        nums = [e.scene_number for e in s.elements]
        self.assertEqual(nums, ["1", "1A", "1a", "A1", "I-1-A", "1.", "110A"])
        self.assertEqual(s.elements[0].text, "INT. HOUSE - DAY")

    def test_transitions(self):
        t = types("Transitions")
        self.assertEqual(t[0], "Transition")   # CUT TO:
        self.assertEqual(t[1], "Transition")   # SMASH CUT TO:
        self.assertEqual(t[2], "Transition")   # FADE TO BLACK.
        self.assertEqual(t[3], "Transition")   # > forced
        self.assertEqual(t[4], "Action")       # trailing spaces: not a transition
        self.assertEqual(t[5], "Transition")
        self.assertEqual(t[6], "Transition")

    def test_notes(self):
        s = fountain.parse(load("Notes"))
        self.assertEqual(s.elements[1].type, "Comment")
        self.assertEqual(s.elements[1].text, "A note.")
        # A multi-line [[...]] block is not a single-line note; it stays action.
        self.assertEqual(s.elements[2].type, "Action")

    def test_boneyard(self):
        s = fountain.parse(load("Boneyard"))
        self.assertEqual([e.type for e in s.elements].count("Boneyard"), 2)
        self.assertEqual(s.elements[1].text.strip(), "This is an inline Boneyard.")

    def test_page_breaks(self):
        s = fountain.parse(load("PageBreaks"))
        self.assertEqual([e.type for e in s.elements],
                         ["Action", "Page Break", "Action", "Page Break", "Action"])

    def test_sections(self):
        s = fountain.parse(load("SectionHeaders"))
        depths = [e.section_depth for e in s.elements]
        self.assertEqual(depths, [1, 1, 1, 1, 1, 2, 3])
        self.assertEqual(s.elements[0].text.strip(), "Act One")

    def test_synopses(self):
        s = fountain.parse(load("Synopses"))
        syn = [e.text.strip() for e in s.elements if e.type == "Synopsis"]
        self.assertEqual(syn, ["This is the first act.", "This is another act.",
                               "THE FINAL ACT"])

    def test_multiline_action(self):
        s = fountain.parse(load("MultilineAction"))
        self.assertEqual(len(s.elements), 3)
        self.assertEqual(s.elements[1].type, "Action")
        self.assertIn("WALTER HILL", s.elements[1].text)

    def test_indented_cues(self):
        s = fountain.parse(load("Indenting"))
        chars = [e for e in s.elements if e.type == "Character"]
        self.assertEqual(len(chars), 2)
        self.assertEqual(chars[0].text.strip(), "BRICK")

    def test_crlf_input(self):
        a = fountain.parse("INT. ROOM - DAY\r\n\r\nAction.\r\n")
        b = fountain.parse("INT. ROOM - DAY\n\nAction.\n")
        self.assertEqual([(e.type, e.text) for e in a.elements],
                         [(e.type, e.text) for e in b.elements])

    def test_line_numbers_match_source(self):
        src = "Title: X\nAuthor: Y\n\nFADE IN:\n\nINT. ROOM - DAY\n\nAction.\n"
        s = fountain.parse(src)
        lines = src.split("\n")
        for e in s.elements:
            self.assertEqual(lines[e.line], e.text.split("\n")[0], e)
        src2 = "INT. ROOM - DAY\n\nAction.\n\nADAM\nHi.\n"
        s2 = fountain.parse(src2)
        lines2 = src2.split("\n")
        for e in s2.elements:
            self.assertEqual(lines2[e.line], e.text.split("\n")[0], e)


class InlineTests(unittest.TestCase):
    def test_bold_italic_underline(self):
        self.assertEqual(fountain.inline("**bold**"), "<strong>bold</strong>")
        self.assertEqual(fountain.inline("*italic*"), "<em>italic</em>")
        self.assertEqual(fountain.inline("_under_"), "<u>under</u>")
        self.assertEqual(fountain.inline("***both***"),
                         "<strong><em>both</em></strong>")

    def test_html_is_escaped(self):
        self.assertIn("&lt;script&gt;", fountain.inline("<script>"))

    def test_inline_note_removed(self):
        self.assertEqual(fountain.inline("Hello [[note]] world"), "Hello  world")


class InlineTokenizerTests(unittest.TestCase):
    CASES = (
        ("plain", "plain", [("plain", False, False, False)]),
        ("*italic*", "italic", [("italic", False, True, False)]),
        ("**bold**", "bold", [("bold", True, False, False)]),
        ("***both***", "both", [("both", True, True, False)]),
        ("_under_", "under", [("under", False, False, True)]),
        (
            "**bold *ital* bold**",
            "bold ital bold",
            [
                ("bold ", True, False, False),
                ("ital", True, True, False),
                (" bold", True, False, False),
            ],
        ),
        (
            "*ital **bold** ital*",
            "ital bold ital",
            [
                ("ital ", False, True, False),
                ("bold", True, True, False),
                (" ital", False, True, False),
            ],
        ),
        (
            "_an **italicized** word within an underlined phrase_",
            "an italicized word within an underlined phrase",
            [
                ("an ", False, False, True),
                ("italicized", True, False, True),
                (" word within an underlined phrase", False, False, True),
            ],
        ),
        ("_**x**_", "x", [("x", True, False, True)]),
        ("*_x_*", "x", [("x", False, True, True)]),
        ("_***x***_", "x", [("x", True, True, True)]),
        (r"**\*9765\***", "*9765*", [("*9765*", True, False, False)]),
        (r"\*not italic\*", "*not italic*",
         [("*not italic*", False, False, False)]),
        (r"\\*x*", r"\x", [("\\", False, False, False),
                            ("x", False, True, False)]),
        (
            "He dialed *69 and then *23, and then hung up.",
            "He dialed *69 and then *23, and then hung up.",
            [("He dialed *69 and then *23, and then hung up.",
              False, False, False)],
        ),
        (
            "He dialed *69 and then 23*, and then hung up.",
            "He dialed 69 and then 23, and then hung up.",
            [
                ("He dialed ", False, False, False),
                ("69 and then 23", False, True, False),
                (", and then hung up.", False, False, False),
            ],
        ),
        (
            r"He dialed *69 and then 23\*, and then hung up.",
            "He dialed *69 and then 23*, and then hung up.",
            [("He dialed *69 and then 23*, and then hung up.",
              False, False, False)],
        ),
        (
            "*share a look.\n\nThis is going to be BAD.*",
            "*share a look.\n\nThis is going to be BAD.*",
            [("*share a look.\n\nThis is going to be BAD.*",
              False, False, False)],
        ),
        (
            "*a* and *b*",
            "a and b",
            [
                ("a", False, True, False),
                (" and ", False, False, False),
                ("b", False, True, False),
            ],
        ),
        (
            "word*ital*word",
            "worditalword",
            [
                ("word", False, False, False),
                ("ital", False, True, False),
                ("word", False, False, False),
            ],
        ),
        ("snake_case_name", "snake_case_name",
         [("snake_case_name", False, False, False)]),
        (
            "**a** and **b**",
            "a and b",
            [
                ("a", True, False, False),
                (" and ", False, False, False),
                ("b", True, False, False),
            ],
        ),
        ("*a**b*", "a**b", [("a**b", False, True, False)]),
        ("***a** b*", "***a** b*", [("***a** b*", False, False, False)]),
        ("**a *b**", "a *b", [("a *b", True, False, False)]),
        ("*italic", "*italic", [("*italic", False, False, False)]),
        ("****x****", "****x****", [("****x****", False, False, False)]),
        ("__x__", "__x__", [("__x__", False, False, False)]),
        ("* *", "* *", [("* *", False, False, False)]),
        ("**", "**", [("**", False, False, False)]),
        ("A [[note]] B", "A  B", [("A  B", False, False, False)]),
        ("A [[multi\nline]] B", "A  B", [("A  B", False, False, False)]),
        ("A [[unclosed B", "A [[unclosed B",
         [("A [[unclosed B", False, False, False)]),
        ("A /* hidden */ B", "A  B", [("A  B", False, False, False)]),
        ("A /* unclosed B", "A /* unclosed B",
         [("A /* unclosed B", False, False, False)]),
        ("A */ B", "A */ B", [("A */ B", False, False, False)]),
        ("A [[*x*]] B", "A  B", [("A  B", False, False, False)]),
        ("A /* *x* */ B", "A  B", [("A  B", False, False, False)]),
        (
            "**a**b",
            "ab",
            [("a", True, False, False), ("b", False, False, False)],
        ),
        (
            "a**b**c",
            "abc",
            [
                ("a", False, False, False),
                ("b", True, False, False),
                ("c", False, False, False),
            ],
        ),
    )

    def test_decision_matrix(self):
        self.assertEqual(len(self.CASES), 40)
        for source, visible, expected in self.CASES:
            with self.subTest(source=source):
                runs = fountain.inline_runs(source)
                self.assertEqual(fountain.visible_text(source), visible)
                self.assertEqual(
                    [(run.text, run.bold, run.italic, run.underline)
                     for run in runs],
                    expected,
                )

    def test_empty_text(self):
        self.assertEqual(fountain.inline_runs(""), [])
        self.assertEqual(fountain.visible_text(""), "")

    def test_escaped_note_opener_is_literal(self):
        self.assertEqual(fountain.visible_text(r"A \[[note]] B"),
                         "A [[note]] B")

    def test_multiline_and_connected_blank_note_removed(self):
        source = "A [[multi\n  \nline]] B"
        self.assertEqual(fountain.visible_text(source), "A  B")
        self.assertEqual(
            [(run.text, run.bold, run.italic, run.underline)
             for run in fountain.inline_runs(source)],
            [("A  B", False, False, False)],
        )

    def test_note_uses_first_closing_delimiter(self):
        self.assertEqual(fountain.visible_text("A [[outer [[inner]] tail"),
                         "A  tail")

    def test_hidden_spans_are_opaque_to_escapes(self):
        self.assertEqual(fountain.visible_text("A [[x\\]] B"), "A  B")
        self.assertEqual(fountain.visible_text("A /* x\\*/ B"), "A  B")

    def test_unclosed_inline_hidden_span_does_not_consume_following_text(self):
        self.assertEqual(fountain.visible_text("A [[unclosed *x*"),
                         "A [[unclosed x")
        self.assertEqual(
            [(run.text, run.bold, run.italic, run.underline)
             for run in fountain.inline_runs("A [[unclosed *x*")],
            [("A [[unclosed ", False, False, False),
             ("x", False, True, False)],
        )
        self.assertEqual(
            [(run.text, run.bold, run.italic, run.underline)
             for run in fountain.inline_runs("A /* unclosed *x*")],
            [("A /* unclosed ", False, False, False),
             ("x", False, True, False)],
        )

    def test_multiline_inline_boneyard_removed(self):
        self.assertEqual(fountain.visible_text("A /* hidden\nmore */ B"),
                         "A  B")

    def test_title_values_are_tokenized_independently(self):
        self.assertEqual(fountain.visible_text("[[open"), "[[open")
        self.assertEqual(fountain.visible_text("close]]"), "close]]")


class Lq08AParserTests(unittest.TestCase):
    def test_stray_boneyard_closer_stays_literal_action(self):
        script = fountain.parse("INT. ROOM - DAY\n\nHe shrugged. */\n")
        action = script.elements[1]
        self.assertEqual(action.type, "Action")
        self.assertEqual(action.text, "He shrugged. */")
        self.assertEqual(fountain.visible_text(action.text), "He shrugged. */")
        self.assertIn("He shrugged. */", fountain.render_pages(script))

    def test_same_line_boneyard_with_trailing_text_is_not_a_block(self):
        script = fountain.parse("INT. ROOM - DAY\n\n/* hidden */ B\n")
        action = script.elements[1]
        self.assertEqual(action.type, "Action")
        self.assertEqual(action.text, "/* hidden */ B")
        self.assertEqual(fountain.visible_text(action.text), " B")

    def test_inline_boneyard_removes_only_hidden_content(self):
        script = fountain.parse(
            "INT. ROOM - DAY\n\nBefore /* hidden */ after.\n")
        action = script.elements[1]
        self.assertEqual(action.type, "Action")
        self.assertEqual(action.text, "Before /* hidden */ after.")
        self.assertEqual(fountain.visible_text(action.text), "Before  after.")

    def test_block_close_preserves_trailing_text(self):
        src = (
            "INT. ROOM - DAY\n\n"
            "/*\n"
            "hidden line\n"
            "still hidden */ visible text\n"
        )
        elements = fountain.parse(src).elements
        self.assertEqual([e.type for e in elements],
                         ["Scene Heading", "Boneyard", "Action"])
        self.assertEqual(elements[1].text, "hidden line\nstill hidden")
        self.assertEqual(elements[2].text, " visible text")
        self.assertEqual(fountain.visible_text(elements[2].text),
                         " visible text")

    def test_unterminated_block_still_hides_to_eof(self):
        src = "INT. ROOM - DAY\n\n/*\nunterminated\nAfter.\n"
        self.assertEqual(
            [(e.type, e.text) for e in fountain.parse(src).elements],
            [("Scene Heading", "INT. ROOM - DAY")],
        )

    def test_action_note_continues_over_connected_blank_line(self):
        src = (
            "His hand [[This section needs work.\n"
            "  \n"
            "Either that or cut it.]] He looks around.\n"
            "\n"
            "Next action.\n"
        )
        elements = fountain.parse(src).elements
        self.assertEqual(
            [(e.type, e.text) for e in elements],
            [
                (
                    "Action",
                    "His hand [[This section needs work.\n"
                    "  \n"
                    "Either that or cut it.]] He looks around.",
                ),
                ("Action", "Next action."),
            ],
        )
        self.assertEqual(fountain.visible_text(elements[0].text),
                         "His hand  He looks around.")

    def test_dialogue_note_continues_over_connected_blank_line(self):
        src = "ADAM\nHello [[note\n  \nmore]] there.\n"
        elements = fountain.parse(src).elements
        self.assertEqual(elements[1].type, "Dialogue")
        self.assertEqual(elements[1].text, "Hello [[note\n  \nmore]] there.")
        self.assertEqual(fountain.visible_text(elements[1].text),
                         "Hello  there.")

    def test_note_continuation_bypasses_line_classification(self):
        src = (
            "Action [[note\n"
            "!not forced\n"
            "~not lyric\n"
            "  indented]] after\n"
        )
        elements = fountain.parse(src).elements
        self.assertEqual(len(elements), 1)
        self.assertEqual(elements[0].type, "Action")
        self.assertEqual(
            elements[0].text,
            "Action [[note\n!not forced\n~not lyric\n  indented]] after",
        )
        self.assertEqual(fountain.visible_text(elements[0].text),
                         "Action  after")

    def test_unconnected_blank_line_terminates_note(self):
        elements = fountain.parse("A [[note\n\nAfter.\n").elements
        self.assertEqual(
            [(e.type, e.text) for e in elements],
            [("Action", "A [[note"), ("Action", "After.")],
        )
        self.assertEqual(fountain.visible_text(elements[0].text), "A [[note")
        self.assertEqual(fountain.visible_text(elements[1].text), "After.")

    def test_unconnected_blank_line_keeps_note_and_closer_literal(self):
        elements = fountain.parse("A [[note\n\nmore]] after\n").elements
        self.assertEqual(
            [(e.type, e.text) for e in elements],
            [("Action", "A [[note"), ("Action", "more]] after")],
        )
        self.assertEqual(fountain.visible_text(elements[1].text),
                         "more]] after")

    def test_unterminated_note_is_literal(self):
        elements = fountain.parse("A [[unclosed\n\nNext.\n").elements
        self.assertEqual([(e.type, e.text) for e in elements],
                         [("Action", "A [[unclosed"), ("Action", "Next.")])
        self.assertEqual(fountain.visible_text(elements[0].text),
                         "A [[unclosed")

    def test_text_after_closing_note_delimiter_is_visible(self):
        first = fountain.parse("A [[note]] B\n").elements[0]
        self.assertEqual(first.type, "Action")
        self.assertEqual(first.text, "A [[note]] B")
        self.assertEqual(fountain.visible_text(first.text), "A  B")
        second = fountain.parse("A [[note\nmore]] after\n").elements[0]
        self.assertEqual(second.type, "Action")
        self.assertEqual(second.text, "A [[note\nmore]] after")
        self.assertEqual(fountain.visible_text(second.text), "A  after")

    def test_single_line_note_comment_behavior_preserved(self):
        elements = fountain.parse("INT. ROOM - DAY\n\n[[single note]]\n").elements
        self.assertEqual(
            [(e.type, e.text) for e in elements],
            [("Scene Heading", "INT. ROOM - DAY"),
             ("Comment", "single note")],
        )

    def test_unclosed_note_does_not_merge_unrelated_elements(self):
        src = (
            "INT. ROOM - DAY\n\n"
            "Action [[unclosed\n"
            "\n"
            "INT. OTHER - NIGHT\n\n"
            "Next.\n"
        )
        self.assertEqual(
            [(e.type, e.text) for e in fountain.parse(src).elements],
            [
                ("Scene Heading", "INT. ROOM - DAY"),
                ("Action", "Action [[unclosed"),
                ("Scene Heading", "INT. OTHER - NIGHT"),
                ("Action", "Next."),
            ],
        )


class _TagCollector(html.parser.HTMLParser):
    """Collect text and open/close events; flags mismatched tags."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.balanced = True
        self.text = []

    def handle_starttag(self, tag, attrs):
        self.stack.append(tag)

    def handle_endtag(self, tag):
        if not self.stack or self.stack[-1] != tag:
            self.balanced = False
            return
        self.stack.pop()

    def handle_data(self, data):
        self.text.append(data)

    def visible(self):
        return "".join(self.text)


class _Capture(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text = []

    def handle_data(self, data):
        self.text.append(data)


def html_text(fragment):
    capture = _Capture()
    capture.feed(fragment)
    capture.close()
    return "".join(capture.text)


class InlineHtmlTests(unittest.TestCase):
    STYLE_CASES = (
        ("plain", "plain", "plain"),
        ("*italic*", "<em>italic</em>", "italic"),
        ("**bold**", "<strong>bold</strong>", "bold"),
        ("***both***", "<strong><em>both</em></strong>", "both"),
        ("_under_", "<u>under</u>", "under"),
        (
            "**bold *ital* bold**",
            "<strong>bold </strong><strong><em>ital</em></strong>"
            "<strong> bold</strong>",
            "bold ital bold",
        ),
        (
            "*ital **bold** ital*",
            "<em>ital </em><strong><em>bold</em></strong><em> ital</em>",
            "ital bold ital",
        ),
        (
            "_an **italicized** word within an underlined phrase_",
            "<u>an </u><strong><u>italicized</u></strong>"
            "<u> word within an underlined phrase</u>",
            "an italicized word within an underlined phrase",
        ),
        ("_**x**_", "<strong><u>x</u></strong>", "x"),
        ("*_x_*", "<em><u>x</u></em>", "x"),
        ("_***x***_", "<strong><em><u>x</u></em></strong>", "x"),
        (
            "*a* and *b*",
            "<em>a</em> and <em>b</em>",
            "a and b",
        ),
        (
            "**a** and **b**",
            "<strong>a</strong> and <strong>b</strong>",
            "a and b",
        ),
    )

    def test_style_rendering(self):
        for source, expected, visible in self.STYLE_CASES:
            with self.subTest(source=source):
                rendered = fountain.inline(source)
                self.assertEqual(rendered, expected)
                self.assertEqual(html_text(rendered), visible)
                collector = _TagCollector()
                collector.feed(rendered)
                collector.close()
                self.assertTrue(collector.balanced)

    def test_empty_and_unstyled_text_are_unwrapped(self):
        self.assertEqual(fountain.inline(""), "")
        self.assertEqual(fountain.inline("plain text"), "plain text")
        self.assertEqual(fountain.inline("****x****"), "****x****")

    def test_html_sensitive_characters_are_escaped_once(self):
        self.assertEqual(fountain.inline("a & b"), "a &amp; b")
        self.assertEqual(fountain.inline("a < b"), "a &lt; b")
        self.assertEqual(fountain.inline("a > b"), "a &gt; b")
        self.assertEqual(fountain.inline('say "hi"'), 'say "hi"')
        self.assertEqual(fountain.inline("it's"), "it's")
        self.assertEqual(
            fountain.inline("*&<>*"), "<em>&amp;&lt;&gt;</em>")
        self.assertEqual(
            fountain.inline("**bold & <safe>**"),
            "<strong>bold &amp; &lt;safe&gt;</strong>",
        )

    def test_original_ampersand_entity_is_escaped_not_double_decoded(self):
        self.assertEqual(fountain.inline("&amp;"), "&amp;amp;")
        self.assertEqual(html_text(fountain.inline("&amp;")), "&amp;")

    def test_raw_html_is_neutralised(self):
        rendered = fountain.inline("<script>alert(1)</script>")
        self.assertNotIn("<script>", rendered)
        self.assertEqual(rendered, "&lt;script&gt;alert(1)&lt;/script&gt;")
        styled = fountain.inline("**<img src=x onerror=1>**")
        self.assertNotIn("<img", styled)
        self.assertIn("&lt;img", styled)

    def test_escaped_delimiters_are_literal(self):
        self.assertEqual(fountain.inline(r"\*not italic\*"), "*not italic*")
        self.assertEqual(fountain.inline(r"\_not under\_"), "_not under_")
        self.assertEqual(
            fountain.inline(r"*\* & <b>\* &amp;*"),
            "<em>* &amp; &lt;b&gt;* &amp;amp;</em>",
        )
        self.assertEqual(fountain.inline("snake_case_name"), "snake_case_name")
        self.assertEqual(fountain.inline("* *"), "* *")

    def test_hidden_spans_removed(self):
        self.assertEqual(fountain.inline("A [[note]] B"), "A  B")
        self.assertEqual(fountain.inline("A [[multi\nline]] B"), "A  B")
        self.assertEqual(fountain.inline("A /* hidden */ B"), "A  B")
        self.assertEqual(fountain.inline("A /* hidden\nmore */ B"), "A  B")
        self.assertEqual(fountain.inline("A [[*x*]] B"), "A  B")
        self.assertEqual(fountain.inline("A /* **x** */ B"), "A  B")
        self.assertNotIn("[[", fountain.inline("A [[note]] B"))
        self.assertNotIn("*/", fountain.inline("A /* note */ B"))

    def test_unterminated_hidden_spans_stay_literal(self):
        self.assertEqual(fountain.inline("A [[unclosed B"), "A [[unclosed B")
        self.assertEqual(fountain.inline("A /* unclosed B"), "A /* unclosed B")
        self.assertEqual(fountain.inline("A */ B"), "A */ B")

    def test_whitespace_is_preserved(self):
        self.assertEqual(fountain.inline("A [[n]]  B"), "A   B")
        self.assertEqual(fountain.inline("  lead and trail  "),
                         "  lead and trail  ")
        self.assertEqual(fountain.inline(" "), " ")

    def test_newlines_are_preserved_without_crossing_styles(self):
        self.assertEqual(fountain.inline("line one\nline two"),
                         "line one\nline two")
        self.assertEqual(fountain.inline("*a*\n*b*"),
                         "<em>a</em>\n<em>b</em>")
        self.assertEqual(fountain.inline("**a\nb**"), "**a\nb**")
        self.assertEqual(fountain.inline("**bold**\n*two*"),
                         "<strong>bold</strong>\n<em>two</em>")

    def test_empty_visible_content(self):
        self.assertEqual(fountain.inline("[[note]]"), "")
        self.assertEqual(fountain.inline("/* hidden */"), "")

    def test_html_matches_tokenizer_visible_text(self):
        sources = [case[0] for case in self.STYLE_CASES] + [
            "A [[note]] B",
            "A /* x */ B",
            r"\*a\* & <b>",
            "line\u00a0*em* & more",
            "**a\nb**",
            "  spaced  ",
            "*_x_* and _***y***_",
        ]
        for source in sources:
            with self.subTest(source=source):
                runs_text = "".join(run.text for run in fountain.inline_runs(source))
                self.assertEqual(runs_text, fountain.visible_text(source))
                self.assertEqual(html_text(fountain.inline(source)), runs_text)


class InlineHtmlIntegrationTests(unittest.TestCase):
    SRC = (
        "INT. OFFICE - DAY\n\n"
        "Mara reads the *letter* and **burns** it.\n\n"
        "MARA\n"
        "I said *no* & nothing more. [[beat]]\n\n"
        "The **note** in the margin /* draft */ is gone.\n\n"
        "<script>alert(1)</script> stays text.\n"
    )

    def test_render_pages_uses_tokenizer_html(self):
        body = fountain.render_pages(fountain.parse(self.SRC))
        self.assertIn("<em>letter</em>", body)
        self.assertIn("<strong>burns</strong>", body)
        self.assertIn("I said <em>no</em> &amp; nothing more.", body)
        self.assertNotIn("[[beat]]", body)
        self.assertNotIn("beat", body)
        self.assertNotIn("/* draft */", body)
        self.assertNotIn("<script>", body)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", body)
        self.assertEqual(html_text(body).count("<script>alert(1)</script>"), 1)

    def test_to_html_matches_inline_adapter(self):
        page = fountain.to_html(self.SRC, "Integration")
        self.assertIn("<em>letter</em>", page)
        self.assertNotIn("[[beat]]", page)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page)

    def test_element_html_escapes_and_styles_once(self):
        element = fountain.Element("Action", "**a & b** *c*")
        self.assertEqual(
            fountain._element_html(element),
            "<p class='action'><strong>a &amp; b</strong> "
            "<em>c</em></p>\n",
        )

    def test_no_legacy_inline_patterns_remain(self):
        for name in ("_BOLD", "_ITALIC", "_UNDERLINE", "_BOLD_ITALIC",
                     "_BOLD_UNDERLINE", "_ITALIC_UNDERLINE",
                     "_BOLD_ITALIC_UNDERLINE", "_INLINE_NOTE"):
            self.assertFalse(hasattr(fountain, name), name)


class PaginationTests(unittest.TestCase):
    def test_explicit_page_break(self):
        pages = fountain.paginate(fountain.parse(load("PageBreaks")).elements)
        self.assertEqual(len(pages), 3)
        self.assertEqual(pages[0][0].text, "Page one.")
        self.assertEqual(pages[2][0].text, "Page three.")

    def test_short_script_is_one_page(self):
        s = fountain.parse("INT. ROOM - DAY\n\nHello.\n")
        self.assertEqual(len(fountain.paginate(s.elements)), 1)

    def test_long_script_splits(self):
        action = "\n\n".join("Action line %d." % i for i in range(120))
        s = fountain.parse("INT. ROOM - DAY\n\n" + action)
        self.assertGreater(len(fountain.paginate(s.elements)), 1)

    def test_scene_heading_keeps_with_next(self):
        # Fill a page almost completely, then add a heading and an action.
        lines = ["Action %d." % i for i in range(45)]
        src = "INT. ROOM - DAY\n\n" + "\n\n".join(lines) + \
              "\n\nINT. NEXT - NIGHT\n\nNext action.\n"
        pages = fountain.paginate(fountain.parse(src).elements)
        last = pages[0]
        self.assertFalse(last[-1].type == "Scene Heading")

    def test_big_fish_page_count(self):
        s = fountain.parse(load("Big Fish"))
        pages = fountain.paginate(s.elements)
        # A feature script lands in the usual range; exact value is a regression
        # guard, not an industry truth.
        self.assertGreater(len(pages), 90)
        self.assertLess(len(pages), 160)

    def test_dual_dialogue_render(self):
        s = fountain.parse(load("DualDialogue"))
        body = fountain.render_pages(s)
        self.assertIn("dual-dialogue-left", body)
        self.assertIn("dual-dialogue-right", body)


def char_styles(runs):
    return [(ch, r.bold, r.italic, r.underline) for r in runs for ch in r.text]

class Lq08EPaginationAnalysisTests(unittest.TestCase):
    def test_height_ignores_inline_markup(self):
        plain = fountain.Element("Action", "A short action line.")
        styled = fountain.Element(
            "Action", "**A short** *action* _line._")
        self.assertEqual(fountain._height(plain), fountain._height(styled))

    def test_height_ignores_hidden_content(self):
        plain = fountain.Element("Action", "Visible text here.")
        noted = fountain.Element(
            "Action", "Visible [[note text]] text /* boneyard */ here.")
        self.assertEqual(fountain._height(plain), fountain._height(noted))

    def test_wrapped_lines_measures_visible_text(self):
        self.assertEqual(
            fountain._wrapped_lines("**bold** text", 20),
            fountain._wrapped_lines("bold text", 20))
        self.assertEqual(
            fountain._wrapped_lines("visible /* boneyard */ text", 20),
            fountain._wrapped_lines("visible  text", 20))

    def test_page_count_ignores_inline_markup(self):
        plain = ["Action line %d." % i for i in range(60)]
        styled = ["**Action line %d.**" % i for i in range(60)]
        plain_pages = fountain.paginate(fountain.parse(
            "INT. ROOM - DAY\n\n" + "\n\n".join(plain)).elements)
        styled_pages = fountain.paginate(fountain.parse(
            "INT. ROOM - DAY\n\n" + "\n\n".join(styled)).elements)
        self.assertGreater(len(styled_pages), 1)
        self.assertEqual([len(p) for p in plain_pages],
                         [len(p) for p in styled_pages])

    def test_page_count_ignores_hidden_content(self):
        base = ["Action line %d." % i for i in range(60)]
        noted = list(base)
        noted[0] = noted[0] + " [[ignore me]]"
        plain_pages = fountain.paginate(fountain.parse(
            "INT. ROOM - DAY\n\n" + "\n\n".join(base)).elements)
        noted_pages = fountain.paginate(fountain.parse(
            "INT. ROOM - DAY\n\n" + "\n\n".join(noted)).elements)
        self.assertEqual([len(p) for p in plain_pages],
                         [len(p) for p in noted_pages])

    def test_serialize_runs_round_trip(self):
        samples = [
            "plain text", "**bold**", "*italic*", "_underline_",
            "***bold italic***", "**a *b* c**", "_a **b** c_",
            "**bold.** next. *it.*", "a\n**b** _c_",
            "**a** **b** **c**",
        ]
        for sample in samples:
            runs = fountain.inline_runs(sample)
            serialized = fountain._serialize_runs(runs)
            self.assertEqual(char_styles(runs),
                             char_styles(fountain.inline_runs(serialized)),
                             sample)

    def test_slice_runs_preserves_characters_and_styles(self):
        runs = fountain.inline_runs("**Bold start. *Italic.* End.**")
        visible = "".join(r.text for r in runs)
        for offset in range(1, len(visible)):
            left = fountain._slice_runs(runs, 0, offset)
            right = fountain._slice_runs(runs, offset, len(visible))
            self.assertEqual("".join(r.text for r in left + right), visible)
            self.assertEqual(char_styles(left + right), char_styles(runs))

    def test_split_dialogue_keeps_style_on_fragments(self):
        speech = "**" + " ".join(
            "Sentence %d." % i for i in range(1, 40)) + "**"
        pre_runs, post_runs = fountain._split_dialogue_runs(
            fountain.Element("Dialogue", speech), 1)
        self.assertTrue(pre_runs)
        self.assertTrue(post_runs)
        self.assertTrue(all(r.bold for r in pre_runs))
        self.assertTrue(all(r.bold for r in post_runs))
        self.assertEqual("".join(r.text for r in pre_runs + post_runs),
                         fountain.visible_text(speech))

    def test_split_dialogue_leaks_no_delimiters(self):
        speech = "**" + " ".join(
            "Sentence %d." % i for i in range(1, 40)) + "**"
        pre_runs, post_runs = fountain._split_dialogue_runs(
            fountain.Element("Dialogue", speech), 1)
        pre = fountain._serialize_fragment(pre_runs)
        post = fountain._serialize_fragment(post_runs)
        self.assertEqual(
            fountain.visible_text(pre) + fountain.visible_text(post),
            fountain.visible_text(speech))
        for piece in (pre, post):
            self.assertNotIn("*", fountain.visible_text(piece))
            self.assertNotIn("_", fountain.visible_text(piece))
            self.assertTrue(all(r.bold or r.text.isspace()
                                for r in fountain.inline_runs(piece)))

    def test_serialize_runs_separates_adjacent_star_tokens(self):
        runs = [fountain.InlineRun("a", bold=True),
                fountain.InlineRun("b", italic=True)]
        serialized = fountain._serialize_runs(runs)
        self.assertIn("/**/", serialized)
        self.assertEqual(char_styles(runs),
                         char_styles(fountain.inline_runs(serialized)))

    def test_serialize_fragment_falls_back_to_escaped_visible_text(self):
        # A literal "_" run that is italic, followed by plain text, cannot be
        # serialized back to markup that re-tokenizes with the same styles.
        runs = [fountain.InlineRun("_", italic=True),
                fountain.InlineRun("a")]
        serialized = fountain._serialize_runs(runs)
        self.assertNotEqual(fountain.visible_text(serialized), "_a")
        self.assertEqual(fountain._serialize_fragment(runs), "\\_a")
        self.assertEqual(fountain.visible_text(
            fountain._serialize_fragment(runs)), "_a")

    def test_split_dialogue_without_sentences_returns_whole_text(self):
        element = fountain.Element("Dialogue", "no sentence boundary here")
        pre, post = fountain._split_dialogue(element, 1)
        self.assertEqual(pre, "")
        self.assertEqual(post, element.text)

    def test_paginate_preserves_dialogue_text_across_pages(self):
        filler = "\n\n".join("Action %d." % i for i in range(40))
        speech = "**" + " ".join(
            "Speech sentence %d." % i for i in range(1, 60)) + "**"
        src = "INT. ROOM - DAY\n\n%s\n\nBOB\n%s\n" % (filler, speech)
        script = fountain.parse(src)
        pages = fountain.paginate(script.elements)
        self.assertGreater(len(pages), 1)
        dialogue = [el for page in pages for el in page
                    if el.type == "Dialogue"]
        self.assertGreater(len(dialogue), 1)
        self.assertEqual(
            "".join(fountain._element_visible_text(el) for el in dialogue),
            fountain.visible_text(speech))
        for el in dialogue:
            runs = fountain.inline_runs(el.text)
            self.assertTrue(runs)
            self.assertTrue(all(r.bold or r.text.isspace() for r in runs),
                            el.text)
        canonical = [el.text for el in script.elements
                     if el.type == "Dialogue"]
        self.assertEqual(canonical, [speech])

    def test_analyse_uses_visible_text(self):
        src = ("INT. **LAB** - DAY [[note]]\n\n"
               "@**Bob**\n\nHello **there**.\n")
        info = fountain.analyse(fountain.parse(src))
        scene = info["scenes"][0]
        self.assertEqual(scene["heading"], "INT. LAB - DAY")
        self.assertEqual(scene["prefix"], "INT")
        self.assertEqual(scene["location"], "LAB")
        self.assertEqual(scene["time"], "DAY")
        self.assertEqual([c["name"] for c in info["characters"]], ["Bob"])

    def test_analyse_heading_without_markup_is_unchanged(self):
        s = fountain.parse(load("Simple"))
        info = fountain.analyse(s)
        headings = [el.text for el in s.elements
                    if el.type == "Scene Heading"]
        self.assertEqual([sc["heading"] for sc in info["scenes"]],
                         [h.strip() for h in headings])


class AnalyseTests(unittest.TestCase):
    def test_scene_parsing(self):
        s = fountain.parse(load("Simple"))
        info = fountain.analyse(s)
        self.assertEqual(info["scene_count"], 3)
        self.assertEqual(info["scenes"][0]["prefix"], "INT")
        self.assertEqual(info["scenes"][0]["location"], "OFFICE")
        self.assertEqual(info["scenes"][0]["time"], "MORNING")
        self.assertEqual(info["scenes"][1]["prefix"], "EXT")
        # The forced scene heading has no INT/EXT prefix and is flagged.
        self.assertIn("slug-format", [f["code"] for f in info["findings"]])

    def test_characters_counted(self):
        s = fountain.parse(load("Dialogue"))
        info = fountain.analyse(s)
        names = {c["name"]: c["lines"] for c in info["characters"]}
        self.assertEqual(names["ADAM"], 5)
        self.assertIn("EVE", names)

    def test_findings_flag_bad_slug(self):
        src = ("INT. ROOM\n\nAction.\n\n"
               "INT. Room - DAY\n\nMore.\n\n"
               "INT. ROOM - NIGHT\n\nEnd.\n")
        info = fountain.analyse(fountain.parse(src))
        codes = [f["code"] for f in info["findings"]]
        self.assertIn("slug-time", codes)
        self.assertIn("location-case", codes)

    def test_dialogue_before_scene(self):
        src = "ADAM\nHello.\n\nINT. ROOM - DAY\n\nAction.\n"
        info = fountain.analyse(fountain.parse(src))
        self.assertIn("dialogue-before-scene",
                      [f["code"] for f in info["findings"]])

    def test_duplicate_scene_number(self):
        src = ("INT. ROOM - DAY #1#\n\nA.\n\nEXT. YARD - NIGHT #1#\n\nB.\n")
        info = fountain.analyse(fountain.parse(src))
        self.assertIn("duplicate-scene-number",
                      [f["code"] for f in info["findings"]])

    def test_outline_sections_and_synopsis(self):
        src = ("# Act One\n\n= Maya finds the letter.\n\n"
               "## Sequence A\n\nINT. ROOM - DAY\n\nAction.\n")
        info = fountain.analyse(fountain.parse(src))
        outline = info["outline"]
        self.assertEqual([item["type"] for item in outline],
                         ["section", "synopsis", "section"])
        self.assertEqual(outline[0]["text"], "Act One")
        self.assertEqual(outline[0]["depth"], 1)
        self.assertEqual(outline[1]["text"], "Maya finds the letter.")
        self.assertEqual(outline[2]["depth"], 2)
        self.assertIn("line", outline[0])

    def test_outline_depth_clamped(self):
        info = fountain.analyse(fountain.parse("##### Deep\n\nAction.\n"))
        self.assertEqual(info["outline"][0]["depth"], 4)

    def test_outline_empty_without_sections(self):
        info = fountain.analyse(fountain.parse("INT. ROOM - DAY\n\nAction.\n"))
        self.assertEqual(info["outline"], [])


class HtmlTests(unittest.TestCase):
    def test_standalone_html_has_classes(self):
        html = fountain.to_html(load("Simple"), "Simple")
        self.assertTrue(html.startswith("<!DOCTYPE html>"))
        for cls in ("scene-heading", "action", "character", "dialogue",
                    "parenthetical", "transition", "page-number"):
            self.assertIn("class='%s'" % cls, html)

    def test_title_page_rendered(self):
        html = fountain.to_html(load("Simple"), "Simple")
        self.assertIn("A Simple Script", html)
        self.assertIn("Nima Yousefi", html)

    def test_ignored_elements_not_rendered(self):
        html = fountain.to_html(load("Simple"), "Simple")
        self.assertNotIn("This text is in the boneyard", html)
        self.assertNotIn("Comment", html)
        self.assertNotIn("This is the first act", html)


class Lq07RobustnessTests(unittest.TestCase):
    def test_indented_non_action_elements_ignore_leading_indentation(self):
        src = (
            "INT. ROOM - DAY\n\n"
            "    INT. GARAGE - NIGHT\n\n"
            "    CUT TO:\n\n"
            "    BRICK\n"
            "    (quietly)\n"
            "    Hello.\n\n"
            "  ===\n\n"
            "    ~Lyric line\n\n"
            "    # Act One\n\n"
            "    = Synopsis\n\n"
            "    [[note]]\n\n"
            "    /* hidden */\n"
        )
        elements = fountain.parse(src).elements
        self.assertEqual(
            [(e.type, e.text) for e in elements],
            [
                ("Scene Heading", "INT. ROOM - DAY"),
                ("Scene Heading", "INT. GARAGE - NIGHT"),
                ("Transition", "CUT TO:"),
                ("Character", "BRICK"),
                ("Parenthetical", "(quietly)"),
                ("Dialogue", "Hello."),
                ("Page Break", "==="),
                ("Lyrics", "~Lyric line"),
                ("Section Heading", " Act One"),
                ("Synopsis", " Synopsis"),
                ("Comment", "note"),
                ("Boneyard", " hidden "),
            ],
        )

    def test_action_indentation_is_preserved(self):
        src = "INT. ROOM - DAY\n\n    indented action\n\n      more indented\n"
        elements = fountain.parse(src).elements
        self.assertEqual(
            [(e.type, e.text) for e in elements],
            [
                ("Scene Heading", "INT. ROOM - DAY"),
                ("Action", "    indented action"),
                ("Action", "      more indented"),
            ],
        )

    def test_leading_blank_lines_preserve_source_line_numbers(self):
        src = "\n\nINT. ROOM - DAY\n\nAction.\n"
        elements = fountain.parse(src).elements
        self.assertEqual(
            [(e.type, e.text, e.line) for e in elements],
            [
                ("Scene Heading", "INT. ROOM - DAY", 2),
                ("Action", "Action.", 4),
            ],
        )

    def test_bom_before_title_page_is_ignored(self):
        src = "\ufeffTitle: My Film\nAuthor: Jane\n\nINT. ROOM - DAY\n"
        script = fountain.parse(src)
        self.assertEqual(script.title_page["title"], ["My Film"])
        self.assertEqual(script.title_page["authors"], ["Jane"])
        self.assertEqual(script.elements[0].type, "Scene Heading")
        self.assertEqual(script.elements[0].text, "INT. ROOM - DAY")

    def test_bom_before_scene_heading_without_title_page(self):
        src = "\ufeffINT. ROOM - DAY\n\nAction.\n"
        script = fountain.parse(src)
        self.assertEqual(script.title_page, {})
        self.assertEqual(script.elements[0].type, "Scene Heading")
        self.assertEqual(script.elements[0].text, "INT. ROOM - DAY")

    def test_leading_spaces_on_initial_action_are_preserved(self):
        script = fountain.parse("   Action.\n")
        self.assertEqual(script.elements[0].type, "Action")
        self.assertEqual(script.elements[0].text, "   Action.")
        self.assertEqual(script.elements[0].line, 0)

    def test_title_page_without_blank_line_preserves_body_text(self):
        src = "Title: X\nAuthor: Y\nINT. ROOM - DAY\n\nAction.\n"
        script = fountain.parse(src)
        self.assertEqual(script.title_page, {})
        self.assertEqual(
            [(e.type, e.text, e.line) for e in script.elements],
            [
                ("Action", "Title: X\nAuthor: Y\nINT. ROOM - DAY", 0),
                ("Action", "Action.", 4),
            ],
        )

    def test_title_page_key_containing_to_is_still_a_title_page(self):
        src = "Title: Back TO:\nAuthor: Jane\n\nINT. ROOM - DAY\n"
        script = fountain.parse(src)
        self.assertEqual(script.title_page["title"], ["Back TO:"])
        self.assertEqual(script.title_page["authors"], ["Jane"])
        self.assertEqual(script.elements[0].text, "INT. ROOM - DAY")

    def test_ambiguous_title_page_without_blank_delimiter_preserves_all_lines(self):
        src = (
            "Title:\n"
            "    My Film\n"
            "INT. ROOM - DAY\n"
            "Action line.\n"
        )
        script = fountain.parse(src)
        self.assertEqual(script.title_page, {})
        combined = "\n".join(e.text for e in script.elements)
        for line in ("Title:", "    My Film", "INT. ROOM - DAY", "Action line."):
            self.assertIn(line, combined)

    def test_forced_scene_heading_requires_period_and_alphanumeric(self):
        cases = (
            (".KITCHEN", "Scene Heading", "KITCHEN"),
            (".1", "Scene Heading", "1"),
            (". KITCHEN", "Action", ". KITCHEN"),
            (".---", "Action", ".---"),
            ("...ellipsis", "Action", "...ellipsis"),
            ("..DOUBLE", "Action", "..DOUBLE"),
        )
        for body, expected_type, expected_text in cases:
            with self.subTest(body=body):
                script = fountain.parse("INT. ROOM - DAY\n\n%s\n" % body)
                element = script.elements[1]
                self.assertEqual(element.type, expected_type)
                self.assertEqual(element.text, expected_text)

    def test_invalid_forced_scene_heading_does_not_become_character_cue(self):
        for body in (". KITCHEN", ".---", "..DOUBLE"):
            with self.subTest(body=body):
                src = "INT. ROOM - DAY\n\n%s\nNext action.\n" % body
                elements = fountain.parse(src).elements
                self.assertEqual(
                    [(e.type, e.text) for e in elements],
                    [
                        ("Scene Heading", "INT. ROOM - DAY"),
                        ("Action", body + "\nNext action."),
                    ],
                )

    def test_boneyard_interior_indentation_is_preserved(self):
        src = (
            "INT. ROOM - DAY\n\n"
            "/*\n"
            "  two spaces\n"
            "\ttab line\n"
            "    four spaces\n"
            "*/\n"
        )
        boneyards = [e for e in fountain.parse(src).elements
                     if e.type == "Boneyard"]
        self.assertEqual(len(boneyards), 1)
        self.assertEqual(boneyards[0].text,
                         "  two spaces\n\ttab line\n    four spaces")

    def test_indented_boneyard_delimiters_preserve_interior_whitespace(self):
        src = ("INT. ROOM - DAY\n\n"
               "    /*\n"
               "      indented interior\n"
               "    */\n")
        elements = fountain.parse(src).elements
        self.assertEqual(
            [(e.type, e.text) for e in elements],
            [
                ("Scene Heading", "INT. ROOM - DAY"),
                ("Boneyard", "      indented interior"),
            ],
        )
        self.assertEqual([e.line for e in elements], [0, 4])

    def test_duplicate_scene_number_reports_second_heading_line(self):
        src = ("INT. ROOM - DAY #1#\n\nA.\n\n"
               "EXT. YARD - NIGHT #1#\n\nB.\n")
        findings = fountain.analyse(fountain.parse(src))["findings"]
        duplicates = [f for f in findings
                      if f["code"] == "duplicate-scene-number"]
        self.assertEqual(len(duplicates), 1)
        self.assertEqual(duplicates[0]["line"], 4)
        self.assertEqual(duplicates[0]["message"], "Duplicate scene number: 1")

    def test_each_duplicate_scene_number_reports_its_own_line(self):
        src = ("INT. A - DAY #1#\n\nA.\n\n"
               "EXT. B - NIGHT #1#\n\nB.\n\n"
               "INT. C - DAY #1#\n\nC.\n")
        findings = fountain.analyse(fountain.parse(src))["findings"]
        duplicates = [f for f in findings
                      if f["code"] == "duplicate-scene-number"]
        self.assertEqual([f["line"] for f in duplicates], [4, 8])

    def test_unique_scene_numbers_do_not_report_duplicates(self):
        src = ("INT. A - DAY #1#\n\nA.\n\n"
               "EXT. B - NIGHT #2#\n\nB.\n")
        findings = fountain.analyse(fountain.parse(src))["findings"]
        self.assertNotIn("duplicate-scene-number",
                         [f["code"] for f in findings])


class TitlePageInlineTests(unittest.TestCase):
    def test_plain_value(self):
        out = fountain.render_title_page({"title": ["Plain Title"]})
        self.assertEqual(
            out, "<div id='script-title'><p class='title'>Plain Title</p></div>")

    def test_basic_styles(self):
        out = fountain.render_title_page(
            {"title": ["**Bold** *Italic* _Under_"]})
        self.assertIn("<strong>Bold</strong>", out)
        self.assertIn("<em>Italic</em>", out)
        self.assertIn("<u>Under</u>", out)

    def test_combined_style_nesting(self):
        out = fountain.render_title_page({"title": ["***All***"]})
        self.assertIn("<strong><em>All</em></strong>", out)

    def test_nested_and_multiple_spans(self):
        out = fountain.render_title_page(
            {"authors": ["**bold *bi* bold** then *it*"]})
        self.assertIn("<strong>bold </strong>", out)
        self.assertIn("<strong><em>bi</em></strong>", out)
        self.assertIn("<strong> bold</strong>", out)
        self.assertIn("<em>it</em>", out)

    def test_html_sensitive_escaping(self):
        out = fountain.render_title_page({"title": ['A & B <tag> "q"']})
        self.assertIn("A &amp; B &lt;tag&gt;", out)
        self.assertIn('"q"', out)
        self.assertNotIn("<tag>", out)

    def test_escaped_delimiters_literal(self):
        out = fountain.render_title_page(
            {"title": [r"\*literal\* \_under\_"]})
        self.assertIn("*literal* _under_", out)
        self.assertNotIn("<em>", out)
        self.assertNotIn("<u>", out)

    def test_notes_and_boneyards_hidden(self):
        out = fountain.render_title_page(
            {"title": ["Before [[note]] after /* boneyard */ end"]})
        self.assertNotIn("note", out)
        self.assertNotIn("boneyard", out)
        self.assertIn("Before  after  end", out)

    def test_multiline_note_hidden(self):
        out = fountain.render_title_page({"title": ["A [[multi\nline]] B"]})
        self.assertNotIn("multi", out)
        self.assertNotIn("line", out)
        self.assertIn("A  B", out)

    def test_empty_after_hidden(self):
        out = fountain.render_title_page({"title": ["[[only note]]"]})
        self.assertEqual(
            out, "<div id='script-title'><p class='title'></p></div>")

    def test_repeated_spaces_preserved(self):
        out = fountain.render_title_page({"title": ["A  B   C"]})
        self.assertIn("A  B   C", out)

    def test_field_structure_and_order(self):
        tp = {"title": ["T"], "credit": ["C"], "authors": ["A"],
              "source": ["S"], "draft date": ["D"], "contact": ["K"],
              "notes": ["N"]}
        out = fountain.render_title_page(tp)
        order = ["class='title'", "class='credit'", "class='authors'",
                 "class='source'", "class='draft-date'", "class='contact'",
                 "class='notes'"]
        positions = [out.index(token) for token in order]
        self.assertEqual(positions, sorted(positions))
        self.assertTrue(out.startswith("<div id='script-title'>"))
        self.assertTrue(out.endswith("</div>"))

    def test_markup_in_one_field_leaves_others_plain(self):
        out = fountain.render_title_page(
            {"title": ["**T**"], "authors": ["A"]})
        self.assertIn("<p class='title'><strong>T</strong></p>", out)
        self.assertIn("<p class='authors'>A</p>", out)


if __name__ == "__main__":
    unittest.main()

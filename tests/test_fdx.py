import unittest
import xml.etree.ElementTree as ET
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


if __name__ == "__main__":
    unittest.main()

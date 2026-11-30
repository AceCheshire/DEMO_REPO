from pathlib import Path
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from style_site_images import IMAGE_NAMES, SVG, style_site_images


class SiteImageTests(unittest.TestCase):
    def test_pages_variants_preserve_diagram_content_and_source_files(self):
        assets = ROOT / "assets"
        originals = {name: (assets / name).read_bytes() for name in IMAGE_NAMES}
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory)
            self.assertEqual(style_site_images(assets, destination), len(originals))
            for name, original in originals.items():
                with self.subTest(image=name):
                    self.assertEqual((assets / name).read_bytes(), original)
                    before = ET.fromstring(original)
                    themed = (destination / name).read_text()
                    after = ET.fromstring(themed)
                    self.assertEqual(before.attrib, after.attrib)
                    self.assertEqual(
                        [(node.tag, node.text, node.get("x"), node.get("y")) for node in before.iter()
                         if node.tag in (f"{SVG}text", f"{SVG}title", f"{SVG}desc")],
                        [(node.tag, node.text, node.get("x"), node.get("y")) for node in after.iter()
                         if node.tag in (f"{SVG}text", f"{SVG}title", f"{SVG}desc")],
                    )
                    self.assertEqual(
                        [node.get("d") for node in before.iter(f"{SVG}path")],
                        [node.get("d") for node in after.iter(f"{SVG}path")],
                    )
                    self.assertEqual(after.find(f"{SVG}rect").get("fill"), "none")
                    self.assertEqual(after.find(f"{SVG}rect").get("stroke"), "none")
                    self.assertIn("prefers-color-scheme: dark", themed)
                    references = set(re.findall(r"var\((--diagram-[\w-]+)\)", themed))
                    definitions = set(re.findall(r"(--diagram-[\w-]+):", themed))
                    self.assertTrue(references)
                    self.assertLessEqual(references, definitions)

    def test_rejects_overwriting_repository_images(self):
        with self.assertRaisesRegex(ValueError, "separately"):
            style_site_images(ROOT / "assets", ROOT / "assets")


if __name__ == "__main__":
    unittest.main()

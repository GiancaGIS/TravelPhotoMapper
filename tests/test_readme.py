"""Check the local images embedded in the project README."""
from html.parser import HTMLParser
from pathlib import Path
import re
import unittest

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]


class ReadmeImages(HTMLParser):
    def __init__(self):
        super().__init__()
        self.images = []

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            values = dict(attrs)
            self.images.append((values.get("alt", ""), values.get("src", "")))


class ReadmeTests(unittest.TestCase):
    def test_readme_images_are_portable_and_readable(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        parser = ReadmeImages()
        parser.feed(text)
        images = parser.images + re.findall(r"!\[([^\]]*)\]\(([^)]*)\)", text)
        self.assertTrue(images)
        for alt, src in images:
            with self.subTest(src=src):
                self.assertTrue(alt.strip())
                self.assertTrue(src.startswith(("images/", "src/travel_photo_mapper/assets/")))
                self.assertNotIn("\\", src)
                path = ROOT / src
                self.assertTrue(path.resolve().is_relative_to(ROOT))
                # Match case even when the checkout uses a case-insensitive filesystem.
                self.assertEqual(path.resolve().relative_to(ROOT).as_posix(), src)
                with Image.open(path) as image:
                    image.verify()

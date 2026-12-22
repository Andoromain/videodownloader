import os
import sys
import unittest
from xml.etree import ElementTree

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "desktop"))
try:
    import icons
except ImportError:
    icons = None


@unittest.skipIf(icons is None, "PyQt5 absent")
class IconsTest(unittest.TestCase):
    def test_file_kind(self):
        self.assertEqual(icons.file_kind("Film.MP4"), "video")
        self.assertEqual(icons.file_kind("a.tar.gz"), "archive")
        self.assertEqual(icons.file_kind("sans-extension"), "file")

    def test_every_shape_is_valid_svg(self):
        for shape in icons.SHAPES.values():
            ElementTree.fromstring(
                icons.SVG.format(size=24, color="#000", shape=shape))


if __name__ == "__main__":
    unittest.main()

import hashlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "desktop"))
import self_update  # noqa: E402

CONTENT = b"nouvelle version" * 1000


class SelfUpdateTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for patch in (
                mock.patch.object(self_update, "data_dir",
                                  return_value=folder.name),
                mock.patch.object(self_update.windows, "ACTIVE", False)):
            patch.start()
            self.addCleanup(patch.stop)
        self.file = {"name": "v.deb", "url": "https://a.example/v.deb",
                     "size": len(CONTENT),
                     "sha256": hashlib.sha256(CONTENT).hexdigest()}
        self.steps = []

    def download(self, content=CONTENT, cancelled=lambda: False):
        with mock.patch("urllib.request.urlopen",
                        return_value=io.BytesIO(content)):
            return self_update.download(self.file, self.steps.append, cancelled)

    def left(self):
        return os.listdir(self_update._folder())

    def test_good_file_is_kept(self):
        with open(self.download(), "rb") as handle:
            self.assertEqual(handle.read(), CONTENT)
        self.assertEqual(self.steps[-1], 100)

    def test_altered_short_or_long_file_is_erased(self):
        for content in (b"X" + CONTENT[1:], CONTENT[:-1], CONTENT + b"X", b""):
            with self.assertRaises(self_update.UpdateFailed):
                self.download(content)
            self.assertEqual(self.left(), [])

    def test_cancel_leaves_nothing(self):
        with self.assertRaises(self_update.Cancelled):
            self.download(cancelled=lambda: True)
        self.assertEqual(self.left(), [])

    def test_install_reports_refusal_and_failure(self):
        for code, text in ((126, "annulée"), (127, "annulée"), (100, "E: non")):
            done = subprocess.CompletedProcess([], code, "", "x\nE: non\n")
            with mock.patch("subprocess.run", return_value=done), \
                    self.assertRaisesRegex(self_update.UpdateFailed, text):
                self_update.install(self.download())
            self.assertEqual(self.left(), [])

    def test_source_code_does_not_replace_itself(self):
        self.assertFalse(self_update.supported())


if __name__ == "__main__":
    unittest.main()

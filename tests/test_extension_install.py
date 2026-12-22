import io
import json
import os
import shutil
import stat
import struct
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "desktop"))
import crx  # noqa: E402
import extension_install as installer  # noqa: E402

SOURCE = os.path.join(ROOT, "extension")


@unittest.skipUnless(shutil.which("openssl"), "openssl absent")
@unittest.skipIf(os.name == "nt", "paquet .deb seulement")
class DeclareTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = folder.name

    def path(self, name):
        return os.path.join(self.root, name.lstrip("/"))

    def declared(self):
        return [os.listdir(self.path(name))
                for name in installer.DECLARATION_DIRS]

    def test_declares_a_readable_signed_archive(self):
        identifier = installer.declare(self.root, SOURCE)
        self.assertRegex(identifier, r"^[a-p]{32}$")
        self.assertEqual(self.declared(), [[f"{identifier}.json"]] * 2)
        with open(self.path("/var/lib/videodownloader/extension.crx"),
                  "rb") as handle:
            content = handle.read()
        self.assertEqual(content[:4], b"Cr24")
        _format, header = struct.unpack("<II", content[4:12])
        with zipfile.ZipFile(io.BytesIO(content[12 + header:])) as archive:
            self.assertIn("manifest.json", archive.namelist())

    def test_key_is_private_and_kept_between_versions(self):
        first = installer.declare(self.root, SOURCE)
        key = self.path("/var/lib/videodownloader/extension-key.pem")
        self.assertEqual(stat.S_IMODE(os.stat(key).st_mode), 0o600)
        self.assertEqual(installer.declare(self.root, SOURCE), first)
        self.assertEqual(self.declared(), [[f"{first}.json"]] * 2)

    def test_lost_key_leaves_no_old_declaration(self):
        installer.declare(self.root, SOURCE)
        os.remove(self.path("/var/lib/videodownloader/extension-key.pem"))
        second = installer.declare(self.root, SOURCE)
        self.assertEqual(self.declared(), [[f"{second}.json"]] * 2)

    def test_withdraw_keeps_other_software(self):
        installer.declare(self.root, SOURCE)
        other = os.path.join(self.path(installer.DECLARATION_DIRS[0]),
                             "other.json")
        with open(other, "w", encoding="utf-8") as handle:
            json.dump({"external_update_url": "https://example.com"}, handle)
        installer.withdraw(self.root)
        self.assertEqual(self.declared(), [["other.json"], []])


class ZipTest(unittest.TestCase):
    def test_same_content_gives_same_archive(self):
        self.assertEqual(crx.zip_folder(SOURCE), crx.zip_folder(SOURCE))

    def test_symlink_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            os.symlink("/etc/hostname", os.path.join(folder, "secret.txt"))
            with self.assertRaises(crx.CrxError):
                crx.zip_folder(folder)


if __name__ == "__main__":
    unittest.main()

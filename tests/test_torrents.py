import base64
import os
import subprocess
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "backend"))
sys.path.insert(0, os.path.join(ROOT, "desktop"))
import api  # noqa: E402
import aria2  # noqa: E402
import autostart  # noqa: E402
import validation  # noqa: E402

TORRENT = b"d8:announce3:url4:infod4:name1:aee"


class TorrentTest(unittest.TestCase):
    def test_only_a_torrent_is_accepted(self):
        good = base64.b64encode(TORRENT).decode()
        self.assertEqual(validation.torrent(good), good)
        for bad in (None, "", "pas du base64 !",
                    base64.b64encode(b"<html>").decode(),
                    "A" * (validation.MAX_TORRENT_BYTES * 2)):
            with self.assertRaises(validation.InvalidInput):
                validation.torrent(bad)

    def test_magnet_keeps_the_trackers(self):
        self.assertEqual(aria2.magnet({"infoHash": "ab", "bittorrent": {
            "info": {"name": "Un & deux"},
            "announceList": [["http://t.example/a?b=1&c"]]}}),
            "magnet:?xt=urn:btih:ab&dn=Un%20%26%20deux"
            "&tr=http%3A%2F%2Ft.example%2Fa%3Fb%3D1%26c")
        self.assertIsNone(aria2.magnet({"files": []}))

    def test_local_file_is_sent_and_not_its_path(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "un film.torrent")
            with open(path, "wb") as handle:
                handle.write(TORRENT)
            urls, rejected = api.parse_urls(f"{path}\nrelatif.torrent")
            self.assertEqual((urls, rejected), ([path], ["relatif.torrent"]))
            with mock.patch.object(api, "request") as request:
                api.add_downloads([{"urls": urls, "category": "default"}])
        request.assert_called_once_with("POST", "/api/torrent", {
            "category": "default",
            "torrent": base64.b64encode(TORRENT).decode()})

    def test_missing_file_is_reported(self):
        with self.assertRaises(api.ApiError):
            api.add_downloads([{"urls": ["/absent/x.torrent"]}])

    def test_row_shows_the_torrent_name(self):
        item = {"dir": "/d", "files": [{"path": "/d/Album/1.mp3"},
                                       {"path": "/d/Album/2.mp3"}],
                "bittorrent": {"info": {"name": "Album"}}}
        row = api.to_row(item)
        self.assertEqual((row["name"], row["path"]), ("Album", "/d/Album"))
        row = api.to_row({"files": [{"path": "[METADATA]Album"}],
                          "bittorrent": {}})
        self.assertEqual(row["name"], "Album (recherche du torrent)")


class AutostartTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patch = mock.patch.dict(os.environ, XDG_CONFIG_HOME=folder.name)
        patch.start()
        self.addCleanup(patch.stop)

    def test_on_then_off(self):
        self.assertFalse(autostart.is_enabled())
        autostart.set_enabled(True)
        self.assertTrue(autostart.is_enabled())
        if shutil.which("desktop-file-validate"):
            subprocess.run(["desktop-file-validate", autostart.path()],
                           check=True)
        autostart.set_enabled(False)
        autostart.set_enabled(False)
        self.assertFalse(os.path.exists(autostart.path()))

    def test_disabled_from_the_desktop_settings(self):
        autostart.set_enabled(True)
        with open(autostart.path(), "a", encoding="utf-8") as handle:
            handle.write("Hidden=true\n")
        self.assertFalse(autostart.is_enabled())

    def test_special_characters_are_quoted(self):
        self.assertEqual(autostart._quote('/a b/$x"%'), '"/a b/\\\\$x\\\\"%%"')


if __name__ == "__main__":
    unittest.main()

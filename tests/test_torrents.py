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
import addresses  # noqa: E402
import autostart  # noqa: E402
import torrent_copies  # noqa: E402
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
            "category": "default", "choose_files": True,
            "torrent": base64.b64encode(TORRENT).decode()})

    def test_missing_file_is_reported(self):
        with self.assertRaises(api.ApiError):
            api.add_downloads([{"urls": ["/absent/x.torrent"]}])

    def test_row_shows_the_torrent_name(self):
        item = {"dir": "/d", "status": "active", "files": [
                    {"index": "1", "path": "/d/Album/1.mp3", "length": "100",
                     "completedLength": "7", "selected": "false"},
                    {"index": "2", "path": "/d/Album/2.mp3", "length": "50",
                     "completedLength": "25", "selected": "true"}],
                "bittorrent": {"info": {"name": "Album"}}}
        row = api.to_row(item)
        self.assertEqual((row["name"], row["path"]), ("Album", os.path.join("/d", "Album")))
        self.assertEqual(row["percent"], 50)  # Seul le fichier choisi compte.
        self.assertEqual(row["torrent_files"][1]["name"], "Album/2.mp3")
        row = api.to_row({"files": [{"path": "[METADATA]Album"}],
                          "bittorrent": {}})
        self.assertEqual(row["name"], "Album (recherche du torrent)")


class SelectFilesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.paths = [os.path.join(folder.name, name) for name in "ab"]
        self.client = aria2.Aria2("/tmp")

    def select(self, indexes, status="paused"):
        info = {"status": status, "bittorrent": {"info": {"name": "x"}},
                "dir": os.path.dirname(self.paths[0]),
                "files": [{"index": str(number), "path": path, "length": "4"}
                          for number, path in enumerate(self.paths, 1)]}
        with mock.patch.object(self.client, "call", side_effect=[
                (info, None), ("OK", None), ("OK", None)]) as call:
            return self.client.select_files("1" * 16, indexes), call

    def test_leftovers_are_cleaned_but_not_an_older_file(self):
        error, call = self.select([1])
        self.assertIsNone(error)
        options = call.call_args_list[1][0][2]
        self.assertEqual((options["select-file"],
                          options["bt-remove-unselected-file"]), ("1", "true"))
        with open(self.paths[1], "w", encoding="utf-8"):
            pass
        options = self.select([1])[1].call_args_list[1][0][2]
        self.assertEqual(options["bt-remove-unselected-file"], "false")

    def test_earlier_download_is_completed_not_overwritten(self):
        for content, check in (("abcd", "true"), ("autre", "false")):
            with open(self.paths[1], "w", encoding="utf-8") as handle:
                handle.write(content)
            options = self.select([1])[1].call_args_list[1][0][2]
            self.assertEqual(options["check-integrity"], check)

    def test_control_file_stays_in_the_folder(self):
        self.assertEqual(aria2.control_path("/d", [{"path": "/d/A/b/1"}]),
                         os.path.join("/d", "A.aria2"))
        self.assertIsNone(aria2.control_path("/d", [{"path": "/e/1"}]))

    def test_bad_choices_are_refused(self):
        self.assertTrue(self.select([3])[0])
        self.assertTrue(self.select([1], "complete")[0])
        for bad in ([], None, ["1,2"], [0], [True]):
            with self.assertRaises(validation.InvalidInput):
                validation.file_indexes(bad)


class CopiesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.copy = os.path.join(folder.name, "a" * 40 + ".torrent")
        self.saved = os.path.join(folder.name, "liste.json")
        with open(self.copy, "w", encoding="utf-8"):
            pass
        self.copies = torrent_copies.TorrentCopies()
        self.copies.restore(self.saved)

    def test_copy_is_removed_only_when_finished(self):
        gid = "1" * 16
        before = self.copies.followed()
        self.copies.add(gid, self.copy)
        self.copies.clean(before, [])  # Ajouté pendant la question.
        for status in ("active", "paused", "error"):
            self.copies.clean(self.copies.followed(),
                              [{"gid": gid, "status": status}])
        self.assertTrue(os.path.exists(self.copy))
        reopened = torrent_copies.TorrentCopies()
        reopened.restore(self.saved)
        reopened.clean(reopened.followed(),
                       [{"gid": gid, "status": "complete"}])
        self.assertFalse(os.path.exists(self.copy))

    def test_other_files_are_never_followed(self):
        torrent_copies.state.write(self.saved, {
            "1" * 16: os.path.join(os.path.dirname(self.copy), "photo.jpg")})
        self.copies.restore(self.saved)
        self.assertFalse(self.copies.followed())


class AddressesTest(unittest.TestCase):
    def test_only_torrents_are_kept(self):
        self.assertEqual(addresses.clean([
            "magnet:?xt=urn:btih:ab", "file:///d/un%20film.torrent",
            "https://a.example/x", "/etc/passwd", "--option", 3,
            "magnet:?a\nhttps://b.example"]),
            ["magnet:?xt=urn:btih:ab", os.path.normpath("/d/un film.torrent")])

    def test_messages_from_another_opening(self):
        values = ["magnet:?xt=urn:btih:ab"]
        self.assertEqual(addresses.decode(addresses.encode(values)), values)
        for bad in (b"", b"{", b"{}", b"\xff", b" " * 300_000):
            self.assertEqual(addresses.decode(bad), [])


@unittest.skipIf(os.name == "nt", "registre : voir test_windows.py")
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

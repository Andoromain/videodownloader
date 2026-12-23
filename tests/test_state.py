import os
import re
import stat
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "backend"))
import aria2  # noqa: E402
import state  # noqa: E402
import updates  # noqa: E402
import version  # noqa: E402
import videos  # noqa: E402


class SavedVideosTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.path = os.path.join(self.folder, "videos.json")
        starter = mock.patch.object(videos.Videos, "_start")
        self.start = starter.start()
        self.addCleanup(starter.stop)

    def saved(self, status, **values):
        job = videos._Job(
            "https://a.example/e/1", "720", self.folder, "0",
            referer="https://a.example/", title="Mon film",
            streams=(("https://b.example/m.m3u8?t=1", ""),))
        job.status = status
        for key, value in values.items():
            setattr(job, key, value)
        return job.to_dict()

    def reopen(self, *jobs):
        state.write(self.path, list(jobs))
        manager = videos.Videos()
        manager.restore(self.path)
        return manager

    def test_running_video_restarts_and_paused_one_waits(self):
        running, paused = self.saved("active", current=1), self.saved("paused")
        manager = self.reopen(running, paused)
        self.start.assert_called_once()
        self.assertEqual(self.start.call_args[0][0].current, 1)
        self.assertEqual(manager.find(paused["id"])["status"], "paused")

    def test_everything_survives_a_second_close(self):
        saved = [self.saved("paused"), self.saved("error", error="refus")]
        self.reopen(*saved).stop()
        self.assertEqual(state.read(self.path), saved)

    def test_purged_line_does_not_come_back(self):
        job = self.saved("complete")
        self.reopen(job).run_action(job["id"], "purge")
        self.assertEqual(state.read(self.path), [])

    def test_bad_lines_are_ignored(self):
        good = self.saved("paused")
        local = {**good, "sources": [["file:///etc/passwd", ""]]}
        option = {**good, "limit": "--exec"}
        manager = self.reopen(None, {}, local, option, good)
        self.assertEqual(list(manager._jobs), [good["id"]])

    def test_damaged_file_is_set_aside(self):
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write("[{")
        videos.Videos().restore(self.path)
        self.assertTrue(os.path.exists(self.path + ".abime"))

    @unittest.skipUnless(os.name == "posix", "droits POSIX")
    def test_list_is_private(self):
        self.reopen(self.saved("paused"))
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)

    def test_retry_starts_from_the_page(self):
        job = self.saved("error", current=1, error="refus")
        manager = self.reopen(job)
        self.assertIsNone(manager.run_action(job["id"], "retry"))
        started = self.start.call_args[0][0]
        self.assertEqual((started.current, started.error), (0, ""))
        self.assertTrue(manager.run_action(job["id"], "retry"))


class RetryFileTest(unittest.TestCase):
    def test_keeps_address_and_options(self):
        client = aria2.Aria2("/tmp")
        answers = [
            ({"status": "error", "files": [{"uris": [
                {"uri": "https://a.example/f"}] * 2}]}, None),
            ({"dir": "/d", "out": "f", "gid": "1"}, None),
            ("2" * 16, None), ("OK", None)]
        with mock.patch.object(client, "call", side_effect=answers) as call:
            self.assertEqual(client.retry("1" * 16), ("2" * 16, None))
        self.assertEqual(call.call_args_list[2][0], (
            "aria2.addUri", ["https://a.example/f"], {"dir": "/d", "out": "f"}))

    def test_running_file_is_refused(self):
        client = aria2.Aria2("/tmp")
        with mock.patch.object(client, "call", return_value=(
                {"status": "active", "files": []}, None)):
            self.assertTrue(client.retry("1" * 16)[1])


class UpdateTest(unittest.TestCase):
    def check(self, tag):
        with mock.patch.object(
                updates, "_latest", return_value=(tag, None)):
            return updates.check(force=True)

    def test_only_a_newer_version_is_announced(self):
        with mock.patch.object(updates, "VERSION", "1.9"):
            self.assertEqual(self.check("v1.10")["latest"], "1.10")
            for tag in ("v1.9", "v1.9.0", "v1.2.3"):
                self.assertIsNone(self.check(tag)["url"], tag)

    def test_installer_must_be_ours_and_have_a_digest(self):
        name = "videodownloader_9.1_amd64.deb"
        good = {"name": name, "size": 5, "digest": "sha256:" + "a" * 64,
                "browser_download_url": f"{updates.DOWNLOAD_URL}v9.1/{name}"}
        with mock.patch.object(updates.sys, "platform", "linux"):
            found = updates._installer({"assets": [{"name": "x"}, good]}, "v9.1")
            self.assertEqual((found["name"], found["sha256"]), (name, "a" * 64))
            for change in ({"digest": None}, {"digest": "md5:1"}, {"size": 0},
                           {"browser_download_url": "https://evil.example/" + name},
                           {"name": "autre.deb"}):
                self.assertIsNone(updates._installer(
                    {"assets": [{**good, **change}]}, "v9.1"), change)
        with mock.patch.object(updates.sys, "platform", "darwin"):
            self.assertIsNone(updates._installer({"assets": [good]}, "v9.1"))

    def test_unexpected_tag_is_refused(self):
        answer = mock.MagicMock()
        answer.__enter__.return_value.read.return_value = (
            b'{"tag_name": "v9/../../evil"}')
        with mock.patch("urllib.request.urlopen", return_value=answer):
            with self.assertRaises(updates.UpdateError):
                updates.check(force=True)

    def test_same_version_everywhere(self):
        with open(os.path.join(ROOT, "setup.py"), encoding="utf-8") as handle:
            declared = re.search(r'version="([^"]+)"', handle.read()).group(1)
        self.assertEqual(declared, version.VERSION)


if __name__ == "__main__":
    unittest.main()

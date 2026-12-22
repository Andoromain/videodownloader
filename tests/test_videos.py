import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
import engine  # noqa: E402
import validation  # noqa: E402
import videos  # noqa: E402


class RouteTest(unittest.TestCase):
    def test_video_pages_and_streams_use_the_engine(self):
        for url in ("https://www.youtube.com/watch?v=abc",
                    "https://youtu.be/abc", "https://vimeo.com/123",
                    "https://x.com/a/status/1",
                    "https://cdn.example.com/a/master.m3u8?t=1"):
            self.assertTrue(videos.needs_engine(url), url)

    def test_files_and_lookalikes_use_aria2(self):
        for url in ("https://example.com/film.mp4",
                    "https://example.com/?u=https://youtu.be/abc",
                    "https://notyoutube.com/watch?v=abc",
                    "https://www.youtube.com/feed", "magnet:?xt=urn:btih:a"):
            self.assertFalse(videos.needs_engine(url), url)


class JobTest(unittest.TestCase):
    def setUp(self):
        self.job = videos._Job("https://youtu.be/abc", "best", "/tmp", "0")
        self.job.status = "active"

    def test_progress_adds_picture_and_sound(self):
        self.job.read('VD-INFO {"title": "A/B", "filesize_approx": 150}')
        for done in (50, 100, 10, 50):
            self.job.read('VD-PROGRESS {"downloaded_bytes": %d}' % done)
        shown = self.job.describe()
        self.assertEqual((shown["completedLength"], shown["totalLength"]),
                         ("150", "150"))
        self.assertEqual(shown["files"][0]["path"], "/tmp/A-B")

    def test_failure_keeps_the_message(self):
        self.job.read("ERROR: [youtube] abc: Video unavailable")
        self.job.finish(1)
        self.assertEqual(self.job.status, "error")
        self.assertIn("Video unavailable", self.job.error)

    def test_pause_is_not_an_error(self):
        self.job.status = "paused"
        self.job.finish(-15)
        self.assertEqual(self.job.status, "paused")

    def test_identifier_is_recognised(self):
        self.assertTrue(validation.is_video_id(self.job.id))
        self.assertFalse(validation.is_video_id("a" * 16))


class CommandTest(unittest.TestCase):
    def test_lowest_limit_wins(self):
        self.assertEqual(videos._rate_options("0", "2M", "500K"),
                         ["--limit-rate", "512000"])
        self.assertEqual(videos._rate_options("0", "0"), [])

    def test_address_cannot_become_an_option(self):
        job = videos._Job("--exec=id", "best", "/tmp", "0")
        with mock.patch.object(engine, "command", return_value=["yt-dlp"]):
            command = videos.Videos()._command(job)
        self.assertEqual(command[-2:], ["--", "--exec=id"])


class EngineTest(unittest.TestCase):
    def test_wrong_digest_installs_nothing(self):
        answers = [b'{"tag_name": "1"}', b"0" * 64 + b"  yt-dlp\n", b"faux"]
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(engine, "data_dir", return_value=folder), \
                mock.patch.object(engine, "_fetch", side_effect=answers):
            with self.assertRaises(engine.EngineError):
                engine.install()
            self.assertEqual(os.listdir(folder), [])

    def test_missing_engine_is_explained(self):
        with mock.patch.object(engine, "engine_path", return_value="/absent"):
            with self.assertRaisesRegex(engine.EngineError, "Moteur vidéo"):
                videos.Videos().add("https://youtu.be/abc", "best", "/tmp")


if __name__ == "__main__":
    unittest.main()

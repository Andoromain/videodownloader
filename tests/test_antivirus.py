import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
import antivirus  # noqa: E402
import clamav  # noqa: E402


class FakeScan:
    """Remplace ClamAV : « virus » dans le contenu déclenche une alerte."""

    calls = []

    def __init__(self, paths):
        FakeScan.calls.append(paths)
        self.returncode, self._output = 0, ""
        for path in paths:
            with open(path, encoding="utf-8") as handle:
                if "virus" in handle.read():
                    self.returncode = 1
                    self._output = f"{path}: Test.Virus-1 FOUND\n"

    def communicate(self):
        return self._output, None

    def kill(self):
        """Déjà fini."""

    def wait(self, _timeout=None):
        return self.returncode


class AntivirusTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        FakeScan.calls = []
        for target, value in (("start", FakeScan),
                              ("program", lambda: "/usr/bin/clamscan")):
            patch = mock.patch.object(clamav, target, value)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(antivirus, "GROUP_DELAY_S", 0.01)
        patch.start()
        self.addCleanup(patch.stop)
        self.scanner = self.open()

    def open(self, finished=()):
        scanner = antivirus.Antivirus()
        scanner.start(os.path.join(self.folder, "etat.json"), finished)
        self.addCleanup(scanner.stop)
        return scanner

    def item(self, gid, *contents, status="complete"):
        files = []
        for number, content in enumerate(contents):
            path = os.path.join(self.folder, f"{gid}-{number}: OK\nx")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(content)
            files.append({"path": path, "selected": "true"})
        return {"gid": gid, "status": status, "files": files}

    def wait(self, scanner, gid):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            result = scanner.describe(gid)
            if result and result["status"] not in antivirus.UNFINISHED:
                return result
            time.sleep(0.01)
        self.fail("analyse non terminée")

    def test_only_the_infected_file_is_deleted(self):
        good, bad = self.item("a", "bon"), self.item("b", "bon", "virus")
        self.scanner.observe([good, bad, self.item("c", "x", status="active")])
        self.assertEqual(self.wait(self.scanner, "a")["status"], "clean")
        self.assertEqual(self.wait(self.scanner, "b"),
                         {"status": "threat", "detail": "Test.Virus-1"})
        self.assertIsNone(self.scanner.describe("c"))
        self.assertTrue(self.scanner.decide("a", delete=True))
        self.assertIsNone(self.scanner.decide("b", delete=True))
        self.assertEqual([os.path.exists(f["path"]) for f in bad["files"]],
                         [True, False])
        self.assertEqual(self.scanner.describe("b")["status"], "deleted")

    def test_threat_survives_removal_and_restart(self):
        self.scanner.observe([self.item("b", "virus")])
        self.wait(self.scanner, "b")
        self.scanner.observe([])
        self.scanner.stop()
        reopened = self.open()
        self.assertEqual([t["gid"] for t in reopened.threats()], ["b"])
        self.assertIsNone(reopened.decide("b", delete=False))
        self.assertEqual(reopened.threats(), [])

    def test_older_downloads_wait_for_a_request(self):
        old = self.item("d", "bon")
        scanner = self.open(finished=["d"])
        scanner.observe([old])
        self.assertIsNone(scanner.describe("d"))
        self.assertIsNone(scanner.scan(old))
        self.assertEqual(self.wait(scanner, "d")["status"], "clean")

    def test_disabled_scans_nothing(self):
        self.scanner.set_enabled(False)
        self.scanner.observe([self.item("a", "virus")])
        self.assertIsNone(self.scanner.describe("a"))
        self.assertEqual(FakeScan.calls, [])

    def test_missing_file_is_not_clean(self):
        item = self.item("a", "bon")
        os.remove(item["files"][0]["path"])
        self.scanner.observe([item])
        self.assertEqual(self.wait(self.scanner, "a")["status"], "failed")


class ClamavTest(unittest.TestCase):
    def test_exit_code_decides(self):
        self.assertEqual(clamav.verdict(0, "/a: X FOUND")[0], "clean")
        self.assertEqual(clamav.verdict(1, "/a: OK\n/a: Win.X-1 FOUND\n"),
                         ("threat", "Win.X-1"))
        self.assertEqual(clamav.verdict(1, "bizarre")[0], "threat")
        self.assertEqual(clamav.verdict(2, "")[0], "failed")
        self.assertEqual(clamav.verdict(
            1, "/a: Heuristics.Limits.Exceeded.MaxScanTime FOUND")[0],
            "incomplete")

    def test_database_age(self):
        answer = mock.Mock(stdout="ClamAV 1.4.3/27980/Thu Apr 23 09:24:41 2026\n")
        with mock.patch.object(clamav, "program", return_value="x"), \
                mock.patch("subprocess.run", return_value=answer):
            self.assertEqual(clamav.database_date().date().isoformat(),
                             "2026-04-23")
            answer.stdout = "ClamAV 1.4.3\n"
            self.assertIsNone(clamav.database_date())
        self.assertTrue(clamav.is_outdated(datetime.now() - timedelta(9)))
        self.assertFalse(clamav.is_outdated(datetime.now() - timedelta(2)))


if __name__ == "__main__":
    unittest.main()

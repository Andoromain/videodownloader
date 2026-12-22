import os
import stat
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
import security  # noqa: E402
import validation  # noqa: E402

HOSTS = security.allowed_hosts(8090)


class SecretsTest(unittest.TestCase):
    def test_token_is_stable_and_private(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(
                os.environ, {"VIDEODOWNLOADER_CONFIG_DIR": folder}):
            token = security.api_token()
            self.assertEqual(token, security.api_token())
            path = os.path.join(folder, security.TOKEN_FILE)
            if os.name == "posix":
                self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)

    def test_token_check(self):
        self.assertTrue(security.token_valid("Bearer abc", "abc"))
        for header in (None, "", "abc", "Bearer ", "Bearer é"):
            self.assertFalse(security.token_valid(header, "abc"))


class ProofTest(unittest.TestCase):
    def test_proof_depends_on_token_challenge_and_port(self):
        proof = security.server_proof("defi", "code", 8090)
        self.assertTrue(security.proof_valid(proof, "defi", "code", 8090))
        for args in ((proof, "autre", "code", 8090),
                     (proof, "defi", "autre", 8090),
                     (proof, "defi", "code", 8091),
                     (None, "defi", "code", 8090),
                     ("é", "defi", "code", 8090)):
            self.assertFalse(security.proof_valid(*args))


class OriginTest(unittest.TestCase):
    def test_hosts(self):
        self.assertTrue(security.host_allowed("localhost:8090", HOSTS))
        for host in (None, "evil.test:8090", "127.0.0.1:80", "localhost"):
            self.assertFalse(security.host_allowed(host, HOSTS))

    def test_origins(self):
        for origin in (None, "http://localhost:8090", "chrome-extension://a"):
            self.assertTrue(security.origin_allowed(origin, HOSTS))
        for origin in ("null", "https://evil.test", "http://localhost:3000"):
            self.assertFalse(security.origin_allowed(origin, HOSTS))


class ValidationTest(unittest.TestCase):
    def refuse(self, func, *args):
        with self.assertRaises(validation.InvalidInput, msg=args):
            func(*args)

    def test_file_names(self):
        self.assertEqual(validation.file_name("film 1.mp4"), "film 1.mp4")
        for name in ("../x", "a/b", "a\\b", ".bashrc", "..", "", "a\nb", 3):
            self.refuse(validation.file_name, name)

    def test_urls(self):
        validation.urls(["https://a.test/x", "magnet:?xt=urn:btih:abc"])
        for value in ([], "https://a", ["file:///etc/passwd"], ["https://"],
                      [None]):
            self.refuse(validation.urls, value)

    def test_folders(self):
        system_folder = "C:\\Windows" if os.name == "nt" else "/etc"
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(
                os.environ, {"HOME": home, "USERPROFILE": home}):
            home = os.path.realpath(home)
            base = os.path.join(home, "downloads")
            self.assertEqual(validation.folder("~/Films", base),
                             os.path.join(home, "Films"))
            os.makedirs(os.path.join(home, ".config"))
            os.symlink(os.path.join(home, ".config"),
                       os.path.join(home, "lien"))
            for path in (home, "~/.config/autostart", "~/a/../.ssh", system_folder,
                         "~/lien/autostart", home + "-autre/x", None):
                self.refuse(validation.folder, path, base)

    def test_options(self):
        options = validation.download_options({
            "split": 4, "bandwidth_limit": "500K", "continue": True,
            "on-download-complete": "/bin/sh", "dir": "/etc"})
        self.assertEqual(options, {"split": "4", "continue": "true",
                                   "max-download-limit": "500K"})
        self.refuse(validation.download_options, {"split": 99})
        self.refuse(validation.download_options, {"bandwidth_limit": "1\nx"})
        self.refuse(validation.global_option, "dir", "/etc")


if __name__ == "__main__":
    unittest.main()

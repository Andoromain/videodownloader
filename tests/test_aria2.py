import os
import socket
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
import aria2  # noqa: E402


class PortOwnerTest(unittest.TestCase):
    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux seulement")
    def test_detects_owner(self):
        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen()
            port = server.getsockname()[1]
            self.assertTrue(aria2.owns_port(os.getpid(), port))
            self.assertFalse(aria2.owns_port(1, port))


class CallTest(unittest.TestCase):
    def test_secret_is_not_sent_when_process_is_dead(self):
        client = aria2.Aria2("/tmp")
        client._proc = mock.Mock()
        client._proc.poll.return_value = 1
        with mock.patch.object(aria2._opener, "open") as opened:
            result, error = client.call("aria2.tellActive")
        opened.assert_not_called()
        self.assertIsNone(result)
        self.assertTrue(error)

    def test_port_taken_by_another_process_is_refused(self):
        client = aria2.Aria2("/tmp")
        client._proc = mock.Mock(pid=1)
        client._proc.poll.return_value = None
        with mock.patch.object(aria2, "_is_listening", return_value=True), \
                mock.patch.object(aria2, "owns_port", return_value=False):
            self.assertFalse(client._wait_ready())


if __name__ == "__main__":
    unittest.main()

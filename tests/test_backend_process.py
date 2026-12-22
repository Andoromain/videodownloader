import io
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "desktop"))
import backend_process as bp  # noqa: E402


class CountPendingTest(unittest.TestCase):
    def test_counts_active_waiting_and_scheduled(self):
        state = {"active": [{}], "waiting": [{}, {}], "stopped": [{}],
                 "scheduled": 1}
        self.assertEqual(bp.count_pending(state), 4)

    def test_empty_state(self):
        self.assertEqual(bp.count_pending({}), 0)

    def test_unknown_when_backend_unreachable(self):
        with mock.patch.object(bp, "get_json", side_effect=OSError("refusé")):
            self.assertIsNone(bp.pending_downloads())


class BackendProcessTest(unittest.TestCase):
    def test_reuses_running_backend_and_never_stops_it(self):
        with mock.patch.object(bp, "is_ready", return_value=True), \
                mock.patch.object(bp.subprocess, "Popen") as popen:
            backend = bp.BackendProcess()
            backend.ensure_started()
            backend.stop()
        popen.assert_not_called()
        self.assertFalse(backend.owned)

    def test_reports_backend_that_exits_at_startup(self):
        with mock.patch.object(bp, "is_ready", return_value=False), \
                mock.patch.object(bp.subprocess, "Popen") as popen:
            popen.return_value.poll.return_value = 1
            backend = bp.BackendProcess()
            with self.assertRaises(bp.BackendError):
                backend.ensure_started()
        self.assertFalse(backend.owned)

    def test_token_is_never_sent_to_an_impostor(self):
        answer = io.BytesIO(b'{"name": "VideoDownloader Backend", "proof": "x"}')
        with mock.patch.object(bp, "api_token", return_value="secret-code"), \
                mock.patch.object(bp.opener, "open",
                                  return_value=answer) as opened:
            with self.assertRaises(bp.UntrustedServerError):
                bp.get_json("/api/downloads")
        self.assertEqual(opened.call_count, 1)
        self.assertNotIn("secret-code", str(opened.call_args))


if __name__ == "__main__":
    unittest.main()

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "desktop"))
import api  # noqa: E402


class PayloadTest(unittest.TestCase):
    def test_one_download_per_url_without_shared_name(self):
        payloads = api.build_payloads(["http://a/1", "http://a/2"], "default",
                                      0, 16, 5, True, out="x.mp4")
        self.assertEqual([p["urls"] for p in payloads],
                         [["http://a/1"], ["http://a/2"]])
        self.assertTrue(all("out" not in p for p in payloads))

    def test_limit_is_sent_in_kilobytes(self):
        payload = api.build_payloads(["http://a/1"], "c", 500, 4, 5, True,
                                     out="x.mp4")[0]
        self.assertEqual(payload["bandwidth_limit"], "500K")
        self.assertEqual(payload["out"], "x.mp4")

    def test_parse_urls_reports_invalid_lines(self):
        self.assertEqual(api.parse_urls(" https://a/b \n\nbonjour\n"),
                         (["https://a/b"], ["bonjour"]))

    def test_one_failure_does_not_stop_other_urls(self):
        with mock.patch.object(api, "request",
                               side_effect=[api.ApiError("non"), {}]) as req:
            with self.assertRaises(api.ApiError):
                api.add_downloads([{"urls": ["a"]}, {"urls": ["b"]}])
        self.assertEqual(req.call_count, 2)


class RowTest(unittest.TestCase):
    def test_row_from_aria2_strings(self):
        row = api.to_row({"gid": "1", "status": "active", "dir": "/d/films",
                          "totalLength": "2048", "completedLength": "1024",
                          "downloadSpeed": "512",
                          "files": [{"path": "/d/films/a.mp4"}]})
        self.assertEqual((row["name"], row["category"], row["percent"],
                          row["size"], row["remaining"]),
                         ("a.mp4", "films", 50, "2,0 Ko", "2 s"))

    def test_row_with_missing_data(self):
        row = api.to_row({"gid": "1", "files": []})
        self.assertEqual((row["name"], row["percent"]), ("1", 0))

    def test_format_size(self):
        self.assertEqual(api.format_size(0), "0 o")
        self.assertEqual(api.format_size(5 * 1024 ** 4), "5,0 To")



class UnfinishedTest(unittest.TestCase):
    def test_unfinished_download_never_shows_100(self):
        item = {"gid": "v1", "totalLength": "10", "completedLength": "10"}
        self.assertEqual(api.to_row({**item, "status": "active"})["percent"], 99)
        self.assertEqual(
            api.to_row({**item, "status": "complete"})["percent"], 100)

    def test_unknown_size_shows_what_is_received(self):
        row = api.to_row({"gid": "v1", "status": "active",
                          "totalLength": "0", "completedLength": "2048"})
        self.assertEqual((row["percent"], row["size"]), (0, "2,0 Ko"))


if __name__ == "__main__":
    unittest.main()

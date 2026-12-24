"""python -m unittest tests.test_threads   (never contacts Threads)"""
import json
import os
import tempfile
import unittest
from unittest import mock

import requests

from autopost import threads


class Resp:
    def __init__(self, data, status=200):
        self.data, self.status_code = data, status

    def json(self):
        return self.data


class Threads(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.root, "data"))
        self.sent, self.username, self.reject_ai, self.lose_publish = [], "howtobuy_ai", False, False
        self.lose_container = False
        for p in (mock.patch.object(threads, "ROOT", self.root), mock.patch.object(threads, "POLL_SECONDS", 0),
                  mock.patch.dict(os.environ, {"THREADS_TOKEN": "tok", "PAGES_BASE_URL": "https://x.io/r"}),
                  mock.patch("requests.get", self.get), mock.patch("requests.post", self.post)):
            p.start()
            self.addCleanup(p.stop)

    def get(self, url, params=None, timeout=None):
        if url.endswith("/me"):
            return Resp({"id": "9", "username": self.username})
        return Resp({"status": "FINISHED"})

    def post(self, url, data=None, timeout=None):
        if self.reject_ai and "is_made_with_ai" in data:
            return Resp({"error": {"message": "Invalid parameter is_made_with_ai"}}, 400)
        if self.lose_container and url.endswith("/threads"):
            raise requests.ConnectionError()
        if url.endswith("threads_publish") and self.lose_publish:
            raise requests.ConnectionError("url with access_token=tok")
        self.sent.append((url.rsplit("/", 1)[1], data))
        return Resp({"id": f"c{len(self.sent)}"})

    def go(self, kind, **entry):
        path = os.path.join(self.root, "data", threads.FILES[kind])
        with open(path, "w") as f:
            json.dump([{"ig_media_id": "1", "caption": "嗨\n\n#聖誕節 #紫然", **entry}], f)
        threads.run(kind)
        with open(path) as f:
            return json.load(f)[0].get("threads")

    def test_reel(self):
        self.assertEqual(self.go("daily", video="media/a.mp4"), "c2")
        body = self.sent[0][1]
        self.assertEqual((body["media_type"], body["video_url"], body["text"], body["topic_tag"], body["is_made_with_ai"]),
                         ("VIDEO", "https://x.io/r/media/a.mp4", "嗨", "聖誕節", "true"))
        self.assertEqual(self.sent[1], ("threads_publish", {"creation_id": "c1", "access_token": "tok"}))

    def test_ai_label_rejected_still_posts(self):
        self.reject_ai = True
        self.assertEqual(self.go("daily", video="media/a.mp4"), "c2")

    def test_dropped_connection_never_posts_without_label(self):
        self.lose_container = True
        self.assertEqual(self.go("daily", video="media/a.mp4"), "failed")
        self.assertEqual(self.sent, [])

    def test_images(self):
        self.assertEqual(self.go("deals", images=["deals/a.jpg"]), "c2")
        self.assertEqual(self.sent[0][1]["media_type"], "IMAGE")
        self.sent.clear()
        self.go("deals", images=["deals/a.jpg", "deals/b.jpg"])
        self.assertNotIn("text", self.sent[0][1])
        self.assertEqual((self.sent[2][1]["media_type"], self.sent[2][1]["children"]), ("CAROUSEL", "c1,c2"))

    def test_failure_is_recorded_not_raised_and_not_retried(self):
        self.lose_publish = True
        with mock.patch("builtins.print") as out:
            self.assertEqual(self.go("daily", video="media/a.mp4"), "failed")
        self.assertNotIn("tok", str(out.call_args_list))
        self.assertIn("可能已經發出去", str(out.call_args_list))
        self.sent.clear()
        self.go("daily", video="media/a.mp4", threads="failed")
        self.assertEqual(self.sent, [])

    def test_skips(self):
        self.assertIsNone(self.go("daily", video="media/a.mp4", ig_media_id=None))
        with mock.patch.dict(os.environ, {"THREADS_TOKEN": ""}):
            self.assertIsNone(self.go("daily", video="media/a.mp4"))
        self.username = "someone_else"
        self.assertEqual(self.go("daily", video="media/a.mp4"), "failed")
        self.assertEqual(self.sent, [])

    def test_text(self):
        self.assertEqual(threads.to_threads_text("a #b c\n\n#x.y #z\n"), ("a #b c", "xy"))
        self.assertEqual(threads.to_threads_text("沒有標籤"), ("沒有標籤", ""))
        text, _ = threads.to_threads_text("🎄" * 200)
        self.assertLessEqual(sum(map(threads._size, text)), 500)


if __name__ == "__main__":
    unittest.main()

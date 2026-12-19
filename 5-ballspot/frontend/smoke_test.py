"""Run from the frontend container against the actual API and model."""
import os
import unittest
from pathlib import Path

import requests

API_URL = os.environ.get("API_URL", "http://localhost:8000")
PHOTOS = Path(__file__).parent / "static"


def upload(name, **params):
    with (PHOTOS / name).open("rb") as photo:
        response = requests.post(f"{API_URL}/predict", files={"file": photo},
                                 params=params, timeout=110)
    response.raise_for_status()
    return response.json()["detections"]


class BallSpotTest(unittest.TestCase):
    def test_ready(self):
        response = requests.get(f"{API_URL}/health", timeout=5)
        self.assertEqual(response.status_code, 200)

    def test_locations(self):
        # Approximate centres marked by hand on the two original photos.
        for name, x, y in [("football.jpg", 355, 1590), ("basketball.jpg", 1760, 1570)]:
            with self.subTest(photo=name):
                balls = upload(name)
                self.assertEqual(len(balls), 1)
                x1, y1, x2, y2 = balls[0]["box"]
                self.assertTrue(x1 < x < x2 and y1 < y < y2)
                self.assertTrue(150 < x2 - x1 < 400 and 150 < y2 - y1 < 400)
                self.assertGreaterEqual(balls[0]["score"], 0.4)

    def test_empty_pitch(self):
        self.assertEqual(upload("field.jpg"), [])

    def test_higher_threshold(self):
        self.assertEqual(upload("football.jpg", threshold=0.99), [])

    def test_invalid_upload(self):
        response = requests.post(f"{API_URL}/predict", files={"file": ("bad.jpg", b"oops")},
                                 timeout=5)
        self.assertEqual(response.status_code, 415)


if __name__ == "__main__":
    unittest.main(verbosity=2)

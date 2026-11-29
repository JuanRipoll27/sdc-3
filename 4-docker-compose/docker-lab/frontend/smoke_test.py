"""Run in the frontend container; verifies HTTP networking and actual job lifecycle."""
import argparse
import io
import os
import time
import requests
from PIL import Image

parser = argparse.ArgumentParser()
parser.add_argument("--basic", action="store_true")
parser.add_argument("--allow-paid", action="store_true")
args = parser.parse_args()
base = os.getenv("API_URL", "http://backend:8000")
prompt = "Technical sketch of a railway in the Austrian Alps"

def post(path, text):
    start = time.perf_counter()
    response = requests.post(base + path, json={"userPrompt": text}, timeout=180)
    response.raise_for_status()
    print(path, response.status_code, round(time.perf_counter() - start, 3), "s", flush=True)
    return response

def verify(data, expected):
    with Image.open(io.BytesIO(data)) as img:
        assert img.format == expected, img.format
        img.verify()

def retrieve(image_id):
    start = time.monotonic()
    processing = 0
    while time.monotonic() - start < 180:
        response = requests.get(base + "/images/" + image_id, timeout=10)
        if response.status_code == 202:
            processing += 1
            time.sleep(.5)
            continue
        response.raise_for_status()
        verify(response.content, "JPEG")
        print("GET", image_id, response.status_code, "pending responses:", processing, flush=True)
        return
    raise RuntimeError("Polling timeout: " + image_id)

response = requests.get(base + "/openapi.json", timeout=10)
response.raise_for_status()
print("Container networking: /openapi.json", response.status_code)
health = requests.get(base + "/health", timeout=10)
health.raise_for_status()
info = health.json()
print("Health:", info)
if info["image_mode"] != "demo" and not args.allow_paid:
    raise SystemExit("Refusing paid requests: use --allow-paid only intentionally.")
verify(post("/images", prompt).content, "PNG")
retrieve(post("/v2/images", prompt).json()["img_id"])
invalid = requests.post(base + "/images", json={"userPrompt": ""}, timeout=10)
assert invalid.status_code == 422, invalid.status_code
print("Empty prompt:", invalid.status_code)
if not args.basic:
    assert info["queue_enabled"], "Start the full Compose stack"
    ids = [post("/v3/images", f"{prompt} / variation {i}").json()["img_id"] for i in range(1, 4)]
    assert len(set(ids)) == 3
    print("Three jobs submitted before retrieving any result:", ids)
    for image_id in ids:
        retrieve(image_id)
print("PASS: all requested smoke checks completed.")

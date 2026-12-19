import os
from io import BytesIO
from time import perf_counter

import numpy as np
import requests
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from PIL import Image, ImageOps

app = FastAPI(title="BallSpot")
MODEL_URL = os.environ.get("MODEL_URL", "http://localhost:8501/v1/models/ball")
BALL_ID = 37  # "sports ball" in TensorFlow's COCO label map
MAX_BYTES = 10 * 1024 * 1024


@app.get("/health")
def health():
    """Wait for the model itself, even if the server is already running."""
    try:
        response = requests.get(MODEL_URL, timeout=3)
        response.raise_for_status()
        versions = response.json()["model_version_status"]
        if any(v["state"] == "AVAILABLE" for v in versions):
            return {"status": "ready", "model": "ball"}
    except (requests.RequestException, KeyError, ValueError):
        pass
    raise HTTPException(503, "TensorFlow Serving is not ready yet.")


def read_image(file):
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Please use an image up to 10 MB.")
    try:
        with Image.open(BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as image:
            if image.width * image.height > 25_000_000:
                raise HTTPException(413, "Please use an image up to 25 megapixels.")
            if getattr(image, "is_animated", False):
                raise HTTPException(415, "Choose a still image.")
            return ImageOps.exif_transpose(image).convert("RGB")
    except Image.DecompressionBombError:
        raise HTTPException(413, "This image is too large.")
    except (OSError, ValueError, SyntaxError):
        raise HTTPException(415, "Please upload a valid JPG, PNG or WebP image.")


def find_balls(prediction, width, height, threshold):
    balls = []
    for i in range(int(prediction["num_detections"])):
        category = prediction["detection_classes"][i]
        score = prediction["detection_scores"][i]
        if category != BALL_ID or score < threshold:
            continue

        # TensorFlow returns fractions in y, x order. Draw on the original photo.
        top, left, bottom, right = prediction["detection_boxes"][i]
        x1 = max(0, round(left * width))
        y1 = max(0, round(top * height))
        x2 = min(width - 1, round(right * width))
        y2 = min(height - 1, round(bottom * height))
        if x1 < x2 and y1 < y2:
            balls.append({"score": score, "box": [x1, y1, x2, y2]})
    return balls


@app.post("/predict")
def predict(file: UploadFile = File(...), threshold: float = Query(0.40, ge=0.1, le=1)):
    """Locate sports balls. Each box is [left, top, right, bottom] in pixels."""
    start = perf_counter()
    image = read_image(file)
    width, height = image.size
    image.thumbnail((512, 512))
    payload = {"instances": [np.asarray(image).tolist()]}

    try:
        response = requests.post(f"{MODEL_URL}:predict", json=payload, timeout=(5, 90))
        response.raise_for_status()
        prediction = response.json()["predictions"][0]
        balls = find_balls(prediction, width, height, threshold)
    except requests.Timeout:
        raise HTTPException(504, "The model took too long to respond. Please retry.")
    except requests.ConnectionError:
        raise HTTPException(503, "Could not reach TensorFlow Serving.")
    except (requests.RequestException, KeyError, ValueError, IndexError, TypeError):
        raise HTTPException(502, "TensorFlow Serving could not process this image.")

    return {
        "width": width,
        "height": height,
        "detections": balls,
        "elapsed_ms": round((perf_counter() - start) * 1000),
    }

import os
from io import BytesIO
from pathlib import Path

import requests
import streamlit as st
from PIL import Image, ImageDraw, ImageFont, ImageOps

API_URL = os.environ.get("API_URL", "http://localhost:8000")
EXAMPLES = {"football": "Football", "basketball": "Basketball", "field": "Empty pitch"}
YELLOW = "#ffda45"
NAVY = "#0a1221"

st.set_page_config(page_title="BallSpot", page_icon="⚽", layout="wide")
st.html("style.css")


def choose_example(name):
    st.session_state.example = name
    st.session_state.upload_id += 1  # Clear the file uploader.
    st.session_state.original = False


def predict(data):
    # Keep one result per session so moving the slider never resends the photo.
    if st.session_state.get("photo") != data:
        with st.spinner("Looking for the ball…"):
            try:
                response = requests.post(
                    f"{API_URL}/predict",
                    files={"file": ("photo", data)},
                    params={"threshold": 0.1},
                    timeout=(5, 105),
                )
                if not response.ok:
                    st.error(response.json()["detail"])
                    st.button("Retry")
                    st.stop()
                st.session_state.result = response.json()
                st.session_state.photo = data
                st.session_state.original = False
            except (requests.RequestException, ValueError, KeyError):
                st.error("Could not reach the detector. Check the backend and try again.")
                st.button("Retry")
                st.stop()
    return st.session_state.result


def draw_boxes(photo, balls):
    result = photo.copy()
    draw = ImageDraw.Draw(result)
    size = max(photo.size)
    stroke = max(2, round(size / 220))
    font = ImageFont.load_default(size=max(12, round(size / 40)))
    for ball in balls:
        x1, y1, x2, y2 = ball["box"]
        label = f'Ball  {ball["score"]:.0%}'
        w = round(draw.textlength(label, font=font)) + 4 * stroke
        h = font.size + 3 * stroke
        # Keep the score inside the photo, even at the top or right edge.
        x = max(0, min(x1, photo.width - w))
        y = y1 - h if y1 >= h else min(y2, photo.height - h)
        draw.rectangle((x1, y1, x2, y2), outline=NAVY, width=stroke + 2)
        draw.rectangle((x1, y1, x2, y2), outline=YELLOW, width=stroke)
        draw.rectangle((x, y, x + w, y + h), fill=YELLOW)
        draw.text((x + w / 2, y + h / 2), label, font=font, fill=NAVY, anchor="mm")
    return result


st.session_state.setdefault("example", "football")
st.session_state.setdefault("upload_id", 0)
try:
    ready = requests.get(f"{API_URL}/health", timeout=4).ok
except requests.RequestException:
    ready = False

st.html(f"""
<div class="topbar">
  <div class="brand">
    <i aria-hidden="true"></i>
    <b>Ball<span>Spot</span></b>
  </div>
  <div class="status {'online' if ready else ''}">{'Model ready' if ready else 'Model offline'}</div>
</div>
""")

controls, preview = st.columns([1, 2.08], gap="large")
with controls:
    st.html('<h1>Find the ball<span>.</span></h1>')
    st.write("Upload a sports photo or try an example. The model will mark each ball it finds.")
    upload = st.file_uploader("Upload a photo", type=["jpg", "jpeg", "png", "webp"],
                              label_visibility="collapsed", key=f"upload_{st.session_state.upload_id}")
    st.html('<div class="subhead">Try an example</div>')
    with st.container(horizontal=True, key="examples"):
        for name, title in EXAMPLES.items():
            active = not upload and st.session_state.example == name
            st.button(title, key=name, type="primary" if active else "secondary",
                      width="stretch", on_click=choose_example, args=(name,))

    confidence = st.slider("Minimum confidence", 10, 95, 40, 5, format="%d%%")
    st.caption("Lower it to see weaker matches. Raise it to hide false detections.")
    save_button = st.empty()

with preview:
    if not ready:
        st.warning("Waiting for the backend and TensorFlow Serving. Check that all three services are running.")
        st.button("Retry")
        st.stop()

    example = st.session_state.example
    data = upload.getvalue() if upload else Path(f"static/{example}.jpg").read_bytes()
    result = predict(data)
    balls = [b for b in result["detections"] if b["score"] >= confidence / 100]
    with Image.open(BytesIO(data)) as image:
        photo = ImageOps.exif_transpose(image).convert("RGB")

    marked = draw_boxes(photo, balls)
    original = st.session_state.get("original", False)
    st.image(photo if original else marked, width="stretch")
    with st.container(horizontal=True, vertical_alignment="center", key="summary"):
        count = len(balls)
        message = "1 ball detected" if count == 1 else f"{count} balls detected"
        best = f'{max(b["score"] for b in balls):.0%}' if balls else "—"
        st.html(f"""
        <div class="numbers">
          <div><small>Result</small><strong>{message}</strong></div>
          <div><small>Top score</small><strong>{best}</strong></div>
          <div><small>Processing</small><strong>{result['elapsed_ms']/1000:.2f} s</strong></div>
        </div>
        """)
        st.toggle("Original", key="original")
    if not balls:
        st.info(f"No ball reached {confidence}% confidence. Try a closer photo or lower the threshold.")
    else:
        output = BytesIO()
        marked.save(output, format="JPEG", quality=95)
        save_button.download_button("Download detection", output.getvalue(), "ballspot.jpg",
                                    "image/jpeg", type="primary", width="stretch",
                                    icon=":material/download:", on_click="ignore")

    if not upload and example == "field":
        st.caption("[Empty pitch](https://commons.wikimedia.org/wiki/File:Empty_football_field_in_Sunday.Covid-19_times.jpg) "
                   "by AfricanadeCuba · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)")

"""StyleLab Lab 4: a prompt studio and a small deployment experiment."""
import io
import os
import time
import requests
import streamlit as st
from PIL import Image
from dotenv import load_dotenv

load_dotenv()
API_URL = os.getenv("API_URL", "http://localhost:8000").rstrip("/")
ROUTES = {"v1": "/images", "v2": "/v2/images", "v3": "/v3/images"}
LABELS = {"v1": "v1 · Synchronous", "v2": "v2 · BackgroundTasks", "v3": "v3 · Redis + RQ"}
PRESETS = {
    "Vienna architecture": ("An elegant Viennese building at dusk", "architectural ink sketch, fine lines"),
    "Alpine railway": ("A futuristic railway crossing the Austrian Alps", "technical blueprint, precise linework"),
    "Mountain poster": ("A snowboarder overlooking a snowy alpine valley", "vintage travel poster, bold composition"),
    "Product concept": ("A minimal contactless payment terminal", "industrial design sketch, clean background"),
    "Custom": ("", ""),
}

st.set_page_config(page_title="StyleLab | Queued Studio", layout="wide")
st.markdown("""
<style>
.block-container {max-width: 1150px; padding-top: 2rem;}
.hero {padding: 1.6rem; border-radius: 16px; background: linear-gradient(110deg,#152238,#304a68); color: white; margin-bottom: 1.3rem;}
.hero h1 {color:white; margin:0; font-size:2.4rem;}
.hero p {color:#dbe9f5; margin:.4rem 0 0;}
.eyebrow {color:#9cccf0; letter-spacing:.13em; font-size:.75rem; text-transform:uppercase;}
</style>
<div class="hero"><div class="eyebrow">Solution Deployment &amp; Communication · Lab 4</div>
<h1>StyleLab / Queued Studio</h1><p>One prompt. Three processing strategies. Measure what changes.</p></div>
""", unsafe_allow_html=True)

try:
    health = requests.get(API_URL + "/health", timeout=4)
    health.raise_for_status()
    info = health.json()
except (requests.RequestException, ValueError):
    info = {}

with st.sidebar:
    st.header("Deployment")
    if info:
        st.success("Backend connected")
        st.caption("Image mode: " + info.get("image_mode", "unknown"))
        st.caption("Queue: " + ("enabled" if info.get("queue_enabled") else "disabled"))
    else:
        st.error("Backend unavailable")
    st.code(API_URL, language="text")
    st.markdown("[FastAPI docs](http://localhost:8000/docs)")
    st.divider()
    st.write("**v1** waits for the image. **v2** returns an ID and uses the API process. **v3** sends work to a separate RQ worker.")
    st.caption("The UI measures client-observed times, including HTTP and polling overhead.")

if info.get("image_mode") == "demo":
    st.info("Demo mode: images are labeled test cards, not AI art. No provider credits are used.")

if "history" not in st.session_state:
    st.session_state.history = []
if "latest" not in st.session_state:
    st.session_state.latest = {}

def generate(mode, prompt):
    start = time.perf_counter()
    response = requests.post(API_URL + ROUTES[mode], json={"userPrompt": prompt}, timeout=180)
    response.raise_for_status()
    accepted = time.perf_counter() - start
    image_id = "-"
    if mode == "v1":
        content = response.content
    else:
        image_id = response.json()["img_id"]
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            result = requests.get(API_URL + "/images/" + image_id, timeout=10)
            if result.status_code == 202:
                time.sleep(0.5)
                continue
            result.raise_for_status()
            content = result.content
            break
        else:
            raise RuntimeError("Polling timed out for " + image_id + ". Check logs; do not resubmit blindly.")
    with Image.open(io.BytesIO(content)) as image:
        image.verify()
    return {"mode": mode, "prompt": prompt, "api_seconds": round(accepted, 3),
            "total_seconds": round(time.perf_counter() - start, 3),
            "id": image_id, "image": content}

st.subheader("01 / Build your prompt")
preset = st.selectbox("Creative direction", list(PRESETS))
subject, style = PRESETS[preset]
left, right = st.columns(2)
with left:
    subject = st.text_area("Subject", value=subject, key="subject_" + preset, max_chars=800)
with right:
    style = st.text_input("Visual style", value=style, key="style_" + preset, max_chars=180)
prompt = ", ".join(part.strip() for part in (subject, style) if part.strip())
st.caption("Final prompt: " + (prompt or "—"))
st.subheader("02 / Choose an execution strategy")
available = ["v1", "v2"] + (["v3"] if info.get("queue_enabled") else [])
selection = st.radio("Processing mode", available, horizontal=True, format_func=LABELS.get)
compare = st.checkbox("Run all available modes with the same prompt (one generation per mode)")
if compare and info.get("image_mode") == "stability":
    st.warning(f"This will make {len(available)} paid provider requests.")
if st.button("Generate artwork", type="primary", disabled=not info or not subject.strip()):
    for mode in (available if compare else [selection]):
        try:
            with st.spinner("Running " + LABELS[mode] + "..."):
                result = generate(mode, prompt)
            st.session_state.latest[mode] = result
            st.session_state.history.append({k: v for k, v in result.items() if k != "image"})
        except (requests.RequestException, ValueError, OSError, RuntimeError, KeyError) as exc:
            st.error(f"{mode}: {exc}")

st.divider()
st.subheader("03 / Compare results")
if st.session_state.latest:
    columns = st.columns(len(st.session_state.latest))
    for col, (mode, result) in zip(columns, st.session_state.latest.items()):
        with col:
            st.markdown("**" + LABELS[mode] + "**")
            st.image(result["image"], use_container_width=True)
            st.metric("API response", f'{result["api_seconds"]:.3f} s')
            st.metric("Image ready", f'{result["total_seconds"]:.3f} s')
            st.caption("Job ID: " + result["id"])
            st.caption(result["prompt"])
            ext = "png" if mode == "v1" else "jpeg"
            st.download_button("Download image", result["image"],
                               file_name=f"stylelab-{mode}.{ext}", mime=f"image/{ext}",
                               key="download_" + mode)
    st.caption("Comparisons are sequential; timings are not a concurrent load test. Real AI images may differ between requests.")
else:
    st.info("Generate an image to see the result and execution metrics.")

if st.session_state.history:
    st.subheader("04 / Session history")
    st.dataframe(st.session_state.history, hide_index=True, use_container_width=True)
    if st.button("Clear session history"):
        st.session_state.history = []
        st.session_state.latest = {}
        st.rerun()
st.caption("StyleLab · Streamlit → FastAPI → optional Redis/RQ → shared image storage")

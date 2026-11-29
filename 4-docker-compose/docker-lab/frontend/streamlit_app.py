"""StyleLab Lab 4: a prompt studio and a small deployment experiment."""
import io
import os
import time
import csv
import requests
import streamlit as st
from PIL import Image
from dotenv import load_dotenv

load_dotenv()
API_URL = os.getenv("API_URL", "http://localhost:8000").rstrip("/")
ROUTES = {"v1": "/images", "v2": "/v2/images", "v3": "/v3/images"}
LABELS = {"v1": "Direct / v1", "v2": "Background / v2", "v3": "Queue / v3"}
DESCRIPTIONS = {"v1": "One request, one finished image.", "v2": "An ID first; work stays in FastAPI.", "v3": "An ID first; a separate RQ worker does the work."}
PRESETS = {
    "Vienna / architectural study": ("An elegant Viennese building at dusk", "architectural ink sketch, fine lines"),
    "Alps / railway blueprint": ("A futuristic railway crossing the Austrian Alps", "technical blueprint, precise linework"),
    "Alps / vintage snow poster": ("A snowboarder overlooking a snowy alpine valley", "vintage travel poster, bold composition"),
    "Product / payment design": ("A minimal contactless payment terminal", "industrial design sketch, clean background"),
    "Custom brief": ("", ""),
}

st.set_page_config(page_title="StyleLab | Queued Studio", layout="wide")
st.markdown("""
<style>
.block-container {max-width: 1250px; padding-top: 3.2rem;}
.hero {padding: 1.65rem 2rem; border-radius: 14px; border: 1px solid #3a5265;
       background: linear-gradient(115deg,#182b3b,#253c4a); color:#ecf1f5; margin-bottom:1rem;}
.hero h1 {color:#ecf1f5; margin:0; font-size:2.65rem; letter-spacing:-.05em;}
.hero p {color:#c4d2dc; margin:.4rem 0 0;}
.eyebrow {color:#e3ae69; letter-spacing:.15em; font-size:.75rem; text-transform:uppercase; font-weight:700;}
.credit-card {padding:1.35rem 1.6rem; border:1px solid #ae8250; border-radius:12px; background:#33291f; color:#f7e6cb;}
.credit-card h3 {color:#f7e6cb; margin:.3rem 0; font-size:1.6rem;}
.credit-card p {margin:.3rem 0; color:#e7d0ac;}
.credit-card .wallet-line {display:flex; align-items:center; gap:14px; margin-top:.8rem;}
.credit-card .empty-wallet {display:inline-flex; align-items:center; justify-content:center;
  width:38px; height:27px; flex:0 0 38px; border:2px solid #e3ae69; border-radius:5px;
  position:relative; background:#473728; box-sizing:border-box;}
.credit-card .empty-wallet::before {content:""; position:absolute; left:3px; right:3px;
  top:-7px; height:5px; border:1px dashed #e3ae69; border-radius:3px;}
.credit-card .empty-wallet::after {content:""; position:absolute; right:-3px; top:7px;
  width:13px; height:10px; border:1px solid #e3ae69; border-radius:3px; background:#473728;}
</style>
<div class="hero"><div class="eyebrow">FHTW · SDC / Lab 04 &nbsp; / &nbsp; Creative systems</div>
<h1>StyleLab / Queued Studio</h1><p>One prompt. Three processing strategies. Measure what changes.</p></div>
""", unsafe_allow_html=True)

try:
    health = requests.get(API_URL + "/health", timeout=4)
    health.raise_for_status()
    info = health.json()
except (requests.RequestException, ValueError):
    info = {}

image_mode = info.get("image_mode", "unknown")
with st.sidebar:
    st.markdown("### Studio monitor")
    if info:
        st.success("Backend connected")
    else:
        st.error("Backend unavailable")
    st.caption("Renderer / " + image_mode.upper())
    st.caption("Redis queue / " + ("enabled" if info.get("queue_enabled") else "disabled"))
    st.code(API_URL, language="text")
    st.markdown("[API reference / Swagger](http://localhost:8000/docs)")
    st.divider()
    st.markdown("### The experiment")
    for mode, desc in DESCRIPTIONS.items():
        st.markdown("**" + LABELS[mode] + "**")
        st.caption(desc)
    st.divider()
    st.caption("Timings include HTTP and polling overhead. The comparison is sequential, not a load test.")

if image_mode == "demo":
    st.info("Sandbox renderer · procedural preview, not AI art. Identical prompts intentionally produce the same preview. No credits used.")
elif image_mode == "stability":
    st.caption("Live renderer · Stability AI / SDXL · provider credits required.")

if "history" not in st.session_state:
    st.session_state.history = []
if "latest" not in st.session_state:
    st.session_state.latest = {}
if "last_error" not in st.session_state:
    st.session_state.last_error = None

class StudioError(RuntimeError):
    def __init__(self, code, message, job_id="-"):
        super().__init__(message)
        self.code, self.job_id = code, job_id

def check_response(response, job_id="-"):
    if response.ok:
        return
    try:
        detail = response.json().get("detail", {})
    except ValueError:
        detail = {}
    if isinstance(detail, dict) and detail.get("code"):
        raise StudioError(detail["code"], detail.get("message", "Generation failed"), job_id)
    response.raise_for_status()

def generate(mode, prompt):
    start = time.perf_counter()
    response = requests.post(API_URL + ROUTES[mode], json={"userPrompt": prompt}, timeout=180)
    check_response(response)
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
            check_response(result, image_id)
            content = result.content
            break
        else:
            raise StudioError("poll_timeout", "Polling timed out. Check logs before resubmitting.", image_id)
    with Image.open(io.BytesIO(content)) as image:
        image.verify()
    return {"mode": mode, "renderer": image_mode, "prompt": prompt,
            "api_seconds": round(accepted, 3), "total_seconds": round(time.perf_counter() - start, 3),
            "id": image_id, "image": content}

st.subheader("01 / Creative brief")
with st.container(border=True):
    preset = st.selectbox("Collection", list(PRESETS))
    subject, style = PRESETS[preset]
    left, right = st.columns([3, 2])
    with left:
        subject = st.text_area("Subject", value=subject, key="subject_" + preset, max_chars=800)
    with right:
        style = st.text_input("Art direction", value=style, key="style_" + preset, max_chars=180)
        st.caption("Add a medium, mood or visual style.")
    prompt = ", ".join(part.strip() for part in (subject, style) if part.strip())
    st.caption("Final brief")
    st.write(prompt or "—")

st.subheader("02 / Execution strategy")
available = ["v1", "v2"] + (["v3"] if info.get("queue_enabled") else [])
with st.container(border=True):
    columns = st.columns(len(available))
    for col, mode in zip(columns, available):
        with col:
            st.markdown("**" + LABELS[mode] + "**")
            st.caption(DESCRIPTIONS[mode])
    selection = st.radio("Processing mode", available, horizontal=True, format_func=LABELS.get)
    compare = st.checkbox("Compare all available modes with the same brief")
    if compare and image_mode == "stability":
        st.warning(f"This makes up to {len(available)} paid provider requests.")
    if st.button("Run studio", type="primary", disabled=not info or not subject.strip(), use_container_width=True):
        st.session_state.latest = {}
        st.session_state.last_error = None
        for mode in (available if compare else [selection]):
            try:
                with st.spinner("Running " + LABELS[mode] + "..."):
                    result = generate(mode, prompt)
                st.session_state.latest[mode] = result
                st.session_state.history.append({k: v for k, v in result.items() if k != "image"})
            except StudioError as exc:
                st.session_state.last_error = {"code": exc.code, "message": str(exc), "mode": mode, "id": exc.job_id}
                if exc.code == "insufficient_credits":
                    break
            except (requests.RequestException, ValueError, OSError, RuntimeError, KeyError) as exc:
                st.session_state.last_error = {"code": "request_failed", "message": str(exc), "mode": mode, "id": "-"}

error = st.session_state.last_error
if error:
    if error["code"] == "insufficient_credits":
        st.markdown("""
<div class="credit-card"><div class="eyebrow">Studio incident / HTTP 402</div>
<h3>Spare some credits, sir?</h3>
<p>Our AI artist is ready to work, but the Stability AI wallet is empty.</p>
<p>The queue works. The worker works. The budget doesn't.</p>
<p class="wallet-line"><span class="empty-wallet" role="img" aria-label="Empty wallet"></span><span>Please top up the provider balance or switch to demo mode.</span></p></div>
""", unsafe_allow_html=True)
        st.caption("Provider rejected the generation. No fake AI image was substituted; remaining comparison requests were skipped.")
    else:
        st.error(error["message"])
    st.caption("Failed mode: " + error["mode"] + " · Job ID: " + error["id"])

st.subheader("03 / Results & performance")
if st.session_state.latest:
    results = list(st.session_state.latest.values())
    columns = st.columns(len(results))
    for col, result in zip(columns, results):
        mode = result["mode"]
        with col:
            with st.container(border=True):
                st.markdown("**" + LABELS[mode] + "**")
                st.caption("PROCEDURAL PREVIEW" if result["renderer"] == "demo" else "STABILITY AI")
                st.image(result["image"], use_container_width=True)
                m1, m2 = st.columns(2)
                m1.metric("API response", f'{result["api_seconds"]:.3f} s')
                m2.metric("Image ready", f'{result["total_seconds"]:.3f} s')
                st.caption("Job ID: " + result["id"])
                ext = "png" if mode == "v1" else "jpeg"
                st.download_button("Download image", result["image"],
                                   file_name=f"stylelab-{mode}.{ext}", mime=f"image/{ext}",
                                   key="download_" + mode, use_container_width=True)
    st.caption("Brief: " + results[0]["prompt"])
    if len(results) > 1:
        st.markdown("#### Latency comparison")
        # Native Streamlit chart; no additional package required.
        chart = {r["mode"]: {"API response": r["api_seconds"], "Image ready": r["total_seconds"]} for r in results}
        import pandas as pd
        st.bar_chart(pd.DataFrame.from_dict(chart, orient="index"), color=["#E3AE69", "#7799B4"])
        st.caption("Seconds · measured at the client. Faster acceptance does not mean faster generation.")
else:
    st.info("Your next result will appear here. Run a creative brief to start.")

if st.session_state.history:
    st.subheader("04 / Experiment log")
    st.dataframe(st.session_state.history, hide_index=True, use_container_width=True)
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=list(st.session_state.history[0]))
    writer.writeheader()
    writer.writerows(st.session_state.history)
    c1, c2 = st.columns(2)
    c1.download_button("Export measurements (CSV)", output.getvalue(), "stylelab-experiment.csv", "text/csv")
    if c2.button("Clear session history"):
        st.session_state.history = []
        st.session_state.latest = {}
        st.session_state.last_error = None
        st.rerun()
st.caption("StyleLab / Queued Studio · local educational deployment · FH Technikum Wien")

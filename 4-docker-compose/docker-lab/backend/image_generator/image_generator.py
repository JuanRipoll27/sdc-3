import hashlib
import io
import textwrap
import time
from PIL import Image, ImageDraw

class ImageGenerator:
    """Course Stable Diffusion adapter plus a clearly labeled local test mode."""
    def __init__(self, api_key, mode):
        self.api_key = api_key
        self.mode = mode.lower()
        if self.mode not in {"demo", "stability"}:
            raise ValueError("IMAGE_MODE must be demo or stability")

    def generate_image(self, text):
        if self.mode == "demo":
            return self.demo_image(text)
        if not self.api_key:
            raise RuntimeError("Missing STABILITY_KEY")
        from .stability_api import StabilityApiGenerator
        raw = StabilityApiGenerator(self.api_key).generate_image(
            text, "blurry, low quality, cropped, watermark, signature")
        if not raw:
            raise RuntimeError("The provider returned no image")
        output = io.BytesIO()
        with Image.open(io.BytesIO(raw)) as img:
            img.convert("RGB").save(output, "PNG")
        return output.getvalue()

    @staticmethod
    def demo_image(text):
        # A predictable delay lets us observe the queue without paying for API calls.
        time.sleep(2)
        rgb = tuple(70 + n % 120 for n in hashlib.sha256(text.encode()).digest()[:3])
        img = Image.new("RGB", (768, 512), "#f2f4f8")
        draw = ImageDraw.Draw(img)
        draw.rectangle((0, 0, 768, 100), fill="#152238")
        draw.text((28, 28), "STYLELAB / QUEUED STUDIO", fill="white")
        draw.text((28, 55), "DEMO - NOT AI GENERATED", fill="#9cccf0")
        for i in range(7):
            draw.rectangle((28 + i * 103, 120, 110 + i * 103, 235),
                           fill=tuple(min(255, v + i * 10) for v in rgb))
        draw.text((28, 260), "Prompt", fill="#152238")
        ascii_text = text.encode("ascii", "replace").decode()
        draw.multiline_text((28, 285), "\n".join(textwrap.wrap(ascii_text, 86)[:12]),
                            fill="#152238", spacing=5)
        buf = io.BytesIO()
        img.save(buf, "PNG")
        return buf.getvalue()

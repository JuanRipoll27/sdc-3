import hashlib
import io
import textwrap
import time
import math
from PIL import Image, ImageDraw, ImageFont
from errors import InsufficientCredits, is_credit_error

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
        try:
            raw = StabilityApiGenerator(self.api_key).generate_image(
                text, "blurry, low quality, cropped, watermark, signature")
        except Exception as exc:
            if is_credit_error(exc):
                raise InsufficientCredits("Provider balance exhausted") from exc
            raise
        if not raw:
            raise RuntimeError("The provider returned no image")
        output = io.BytesIO()
        with Image.open(io.BytesIO(raw)) as img:
            img.convert("RGB").save(output, "PNG")
        return output.getvalue()

    @staticmethod
    def demo_image(text):
        # Same prompt -> same procedural test card. No AI or provider call.
        time.sleep(2)
        digest = hashlib.sha256(text.encode()).digest()
        img = Image.new("RGB", (960, 640), "#0e1925")
        draw = ImageDraw.Draw(img)
        small = ImageFont.load_default(size=17)
        medium = ImageFont.load_default(size=24)
        large = ImageFont.load_default(size=40)
        accent = tuple(100 + n % 145 for n in digest[:3])
        draw.rectangle((0, 0, 960, 90), fill="#15283a")
        draw.text((34, 20), "STYLELAB / FIELD NOTES", font=medium, fill="#ecf1f5")
        draw.text((34, 56), "PROCEDURAL PREVIEW  /  NOT AI GENERATED", font=small, fill="#a8bdce")
        # A prompt-derived abstract contour plot, not a depiction of the subject.
        for x in range(35, 930, 45):
            draw.line((x, 110, x, 415), fill="#25394b", width=1)
        for y in range(115, 416, 40):
            draw.line((35, y, 925, y), fill="#25394b", width=1)
        for i in range(13):
            points = []
            for x in range(35, 926, 3):
                y = 130 + i * 19 + 27 * math.sin(x / 110 + digest[3] / 30 + i * .12)
                y += 14 * math.sin(x / 48 + digest[4] / 30 + i * .22)
                points.append((x, y))
            draw.line(points, fill=accent if i % 3 == 0 else "#55758a", width=2)
        draw.rounded_rectangle((34, 434, 926, 606), radius=14, fill="#15283a")
        draw.text((54, 451), "PROMPT STUDY  /  " + digest.hex()[:8].upper(), font=small, fill=accent)
        ascii_text = text.encode("ascii", "replace").decode()
        lines = textwrap.wrap(ascii_text, 76)
        display = lines[:3]
        if len(lines) > 3:
            display[-1] = display[-1][:72] + "..."
        draw.multiline_text((54, 486), "\n".join(display), font=medium, fill="#ecf1f5", spacing=7)
        buf = io.BytesIO()
        img.save(buf, "PNG")
        return buf.getvalue()

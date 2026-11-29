import io
import logging
from PIL import Image
from dependencies import get_image_generator, get_upload_folder

logger = logging.getLogger(__name__)

def gen_image_task(image_id, user_prompt):
    """Same image task for BackgroundTasks and RQ, with shared storage."""
    folder = get_upload_folder()
    output = folder / f"{image_id}.jpeg"
    temporary = folder / f"{image_id}.tmp"
    error = folder / f"{image_id}.failed"
    try:
        data = get_image_generator().generate_image(user_prompt)
        with Image.open(io.BytesIO(data)) as img:
            img.convert("RGB").save(temporary, "JPEG")
        temporary.replace(output)
    except Exception:
        logger.exception("Image job failed: %s", image_id)
        error.write_text("Generation failed; check backend or worker logs.", encoding="utf-8")
        raise
    finally:
        temporary.unlink(missing_ok=True)

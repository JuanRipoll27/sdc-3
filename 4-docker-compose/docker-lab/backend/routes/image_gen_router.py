import logging
import json
from errors import public_error
from uuid import UUID, uuid4
from fastapi import APIRouter, BackgroundTasks, HTTPException
from fastapi.responses import Response, FileResponse, JSONResponse
from pydantic import BaseModel, Field
from redis.exceptions import RedisError
from dependencies import get_image_generator, get_queue, get_upload_folder, queue_enabled
from tasks import gen_image_task

router = APIRouter()
logger = logging.getLogger(__name__)

class ImageModel(BaseModel):
    userPrompt: str = Field(min_length=1, max_length=1000)

def prompt_text(request):
    value = request.userPrompt.strip()
    if not value:
        raise HTTPException(422, "Enter a non-empty prompt")
    return value

@router.post("/images", responses={200: {"content": {"image/png": {}}}})
def sync_image(request: ImageModel):
    prompt = prompt_text(request)
    try:
        data = get_image_generator().generate_image(prompt)
    except Exception as exc:
        logger.exception("Synchronous generation failed")
        detail = public_error(exc)
        raise HTTPException(detail["http_status"], detail) from exc
    return Response(content=data, media_type="image/png")

@router.post("/v2/images")
def background_image(request: ImageModel, background_tasks: BackgroundTasks):
    prompt = prompt_text(request)
    image_id = str(uuid4())
    background_tasks.add_task(gen_image_task, image_id, prompt)
    return {"img_id": image_id}

@router.post("/v3/images")
def queued_image(request: ImageModel):
    prompt = prompt_text(request)
    if not queue_enabled():
        raise HTTPException(503, "Start the full Compose stack to use v3")
    image_id = str(uuid4())
    try:
        get_queue().enqueue(gen_image_task, image_id, prompt, job_id=image_id)
    except RedisError:
        raise HTTPException(503, "Redis queue is unavailable")
    return {"img_id": image_id}

@router.get("/images/{image_id}", responses={200: {"content": {"image/jpeg": {}}}, 202: {"description": "Processing"}})
def get_image(image_id: UUID):
    folder = get_upload_folder()
    file_path = folder / f"{image_id}.jpeg"
    if file_path.exists():
        return FileResponse(file_path, media_type="image/jpeg")
    failure = folder / f"{image_id}.failed"
    if failure.exists():
        try:
            detail = json.loads(failure.read_text(encoding="utf-8"))
            if not isinstance(detail, dict) or detail.get("http_status") not in (402, 502):
                raise ValueError("Invalid failure record")
        except (ValueError, OSError):
            detail = {"code": "generation_failed", "message": "Image job failed; check logs.", "http_status": 502}
        raise HTTPException(detail["http_status"], detail)
    return JSONResponse({"status": "processing"}, status_code=202)

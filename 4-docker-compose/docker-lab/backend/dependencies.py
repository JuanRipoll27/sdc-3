import os
from pathlib import Path
from dotenv import load_dotenv
from redis import Redis
from rq import Queue
from image_generator import ImageGenerator

load_dotenv()

def get_image_generator():
    return ImageGenerator(os.getenv("STABILITY_KEY", ""), os.getenv("IMAGE_MODE", "demo"))

def get_redis_connection():
    return Redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379/0"),
                          socket_connect_timeout=3, socket_timeout=5)

def get_queue():
    return Queue("default", connection=get_redis_connection(), default_timeout=300)

def get_upload_folder():
    folder = Path(os.getenv("UPLOAD_FOLDER", "./images"))
    folder.mkdir(parents=True, exist_ok=True)
    return folder

def queue_enabled():
    return os.getenv("QUEUE_ENABLED", "false").lower() == "true"

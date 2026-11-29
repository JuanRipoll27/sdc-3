import os
from fastapi import FastAPI
from dependencies import queue_enabled
from routes import image_gen_router

app = FastAPI(title="StyleLab | Queued Studio API",
              description="Compare synchronous, background and Redis-queued image generation.",
              version="2.0.0")
app.include_router(image_gen_router)

@app.get("/")
def root():
    return {"service": "StyleLab Queued Studio", "docs": "/docs"}

@app.get("/health")
def health():
    return {"status": "ok", "image_mode": os.getenv("IMAGE_MODE", "demo"),
            "queue_enabled": queue_enabled()}

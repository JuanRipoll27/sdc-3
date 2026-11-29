# Five-minute walkthrough

1. "In the previous lab I built StyleLab for style transfer. This version extends the idea to prompt-based generation and compares three execution strategies."
2. Show the two Dockerfiles, explain WORKDIR, COPY, uv pip installation, EXPOSE and CMD.
3. Explain manual network image-lab and API_URL=http://backend:8000. The backend is not localhost from the frontend's point of view.
4. Show docker compose ps, Redis PONG, and the shared volume.
5. Generate one prompt across v1/v2/v3 in demo mode. Explain API response time versus total image-ready time. Demo mode is a labeled infrastructure test, not AI output.
6. Run the smoke test; the three v3 POSTs return IDs while the worker is still processing. Use those IDs for GET requests. Show worker logs.
7. Explain that BackgroundTasks run in the API process, while RQ separates processing into workers. More workers increase throughput, not per-job speed.
8. Explain failure handling: the original missing-file response is 202 indefinitely. Here known failures are recorded and the UI has a polling deadline; an explicit job-state endpoint would be a further improvement.
9. Explain the provider balance error and the friendly HTTP 402 message. The initial live request reached Stability AI but was rejected for insufficient credits. If funded credentials become available, demonstrate real generation; otherwise use the clearly labeled procedural preview.

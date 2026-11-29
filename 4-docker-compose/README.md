# StyleLab / Queued Studio

SDC — Lab 4 | FH Technikum Wien

This project continues StyleLab from Lab 3. Instead of applying styles to existing photos, this version takes a text prompt and sends it to the image generation API. The main idea is to compare how the same task behaves with three different ways of processing a request.

The Streamlit app has a few presets inspired by Vienna and the Alps, a custom prompt option, a comparison of response times and an option to export the results to CSV.

## Run locally

Docker Desktop needs to be running. From PowerShell:

```powershell
git clone --branch feature/stylelab-queued-studio https://github.com/JuanRipoll27/sdc-3.git
cd sdc-3/4-docker-compose/docker-lab
Copy-Item backend/.env.example backend/.env
docker compose up -d --build
```

If the repository is already cloned, use the existing folder. Only copy the environment file the first time.

- Frontend: http://localhost:8501
- API docs: http://localhost:8000/docs
- Health check: http://localhost:8000/health

The default configuration uses demo mode, which generates a simple procedural preview with a two-second delay. It is not an AI-generated image, but it makes it possible to test the full setup without using API credits.

## How it works

```mermaid
flowchart LR
    Browser --> Frontend["Streamlit :8501"]
    Frontend --> Backend["FastAPI :8000"]
    Backend --> Provider["Stability AI"]
    Backend --> Redis
    Redis --> Worker["RQ worker"]
    Worker --> Provider
    Worker --> Images["Shared image volume"]
    Backend <--> Images
```

The frontend calls `http://backend:8000` inside the Docker network. Redis is available at `redis://redis:6379/0`. The backend and worker share a volume mounted at `/app/images`, so the API can retrieve images created by the worker.

| Mode | Endpoint | Response |
| --- | --- | --- |
| v1 — Direct | POST /images | PNG (200) |
| v2 — BackgroundTasks | POST /v2/images | Image ID (200) |
| v3 — Redis + RQ | POST /v3/images | Image ID (200) |

For v2 and v3, the frontend polls `GET /images/{image_id}` until the image is ready. It gets 202 while waiting and 200 with a JPEG once the image is available. Empty prompts return 422.

## Docker lab

The backend and frontend have separate Dockerfiles. Both use Python 3.11 and uv to install the dependencies from their requirements files.

### Manual containers

From the `docker-lab` directory, with no Compose stack running:

```powershell
docker network create image-lab
docker build -t backend-img-generator ./backend
docker run -d --name backend --network image-lab --env-file ./backend/.env -p 8000:8000 backend-img-generator
docker build -t frontend-img-generator ./frontend
docker run -d --name frontend --network image-lab -e API_URL=http://backend:8000 -p 8501:8501 frontend-img-generator

docker network inspect image-lab
docker exec frontend printenv API_URL
docker exec frontend python smoke_test.py --basic
docker rm -f frontend backend
```

Reuse the network if it already exists and wait for the backend to start before testing.

### Docker Compose

The basic version runs the two application containers:

```powershell
docker compose -f compose.basic.yml up -d --build
docker compose -f compose.basic.yml exec -T frontend python smoke_test.py --basic
docker compose -f compose.basic.yml down
```

The main `docker-compose.yml` also includes the optional Redis exercise, with a separate RQ worker and shared image storage:

```powershell
docker compose up -d --build
docker compose ps
docker compose exec redis redis-cli ping
docker compose exec -T frontend python smoke_test.py
docker compose exec -T backend python -m unittest test_errors -v
docker compose logs --tail=80 worker
```

Run the tests in demo mode. The full smoke test submits three v3 jobs before retrieving any of them, so it is possible to see the worker processing them one by one.

## Results

Local tests on Windows / Docker Desktop, 29 November 2026.

| Test | Result |
| --- | --- |
| Manual network and container communication | PASS |
| Basic Compose | PASS |
| Full Compose and Redis | PASS / PONG |
| Three queued jobs | All images retrieved |
| Error handling unit tests | 3/3 passed |
| Empty prompt | 422 |

Example from the UI using the same Alpine railway prompt in demo mode:

| Mode | API response | Image ready |
| --- | ---: | ---: |
| v1 | 2.016 s | 2.050 s |
| v2 | 0.004 s | 2.031 s |
| v3 | 0.045 s | 2.580 s |

What I found interesting in this test was the difference between response time and actual processing time. The async versions return an ID almost immediately, but the image still takes around two seconds or more to be ready. Redis is useful because the work can be handled by separate workers, not because it makes one generation faster.

The timings are from one demo run, including HTTP and polling overhead. They are not a benchmark of the Stable Diffusion model.

The last full smoke test also passed, with three separate v3 IDs returned in 0.028, 0.007 and 0.007 seconds. All three images were retrieved with HTTP 200.

## Stability AI

To use the actual image generator, edit `backend/.env` locally:

```ini
IMAGE_MODE=stability
STABILITY_KEY=YOUR_AUTHORIZED_KEY
```

```powershell
docker compose up -d --force-recreate backend worker
```

The request reached Stability AI, but the course account returned `RESOURCE_EXHAUSTED` due to insufficient balance. Real image generation could not be completed. The API now returns 402 for this specific error, and the frontend displays a message instead of waiting indefinitely. This was verified with a live v1 request; the shared async error path was tested offline.

Switch back to `IMAGE_MODE=demo` and recreate the backend and worker to run the local tests. API keys are not included in the repository.

## Stop the application

```powershell
docker compose down
```

The named volumes are preserved.

Course references: [Docker Compose lab](https://github.com/fhtw-dsc-inf/sdc-4-docker-compose) and [uv Docker example](https://github.com/codingmoh/uv_example_setup). The original Stability SDK adapter and assignment notebook are included in the project.

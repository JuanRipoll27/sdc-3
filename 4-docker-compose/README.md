# SDC Lab 4 — StyleLab / Queued Studio

**Solution Deployment & Communication · FH Technikum Wien**

StyleLab began in Lab 3 as a neural style-transfer application. This Lab 4 version retains its design and image-studio concept, but uses the course's text-to-image API and focuses on deployment and asynchronous processing.

## What is new

- Prompt presets inspired by Vienna, the Alps, and product design.
- Three execution modes using the course's actual endpoint contract: synchronous, FastAPI BackgroundTasks, and Redis/RQ.
- An optional side-by-side comparison of client-observed API response time vs. total time until the image is ready, job IDs, downloadable results and a session history.
- Separate frontend/backend Dockerfiles, a two-service Compose example, a complete four-service Compose stack, healthchecks, and shared image storage.
- A labeled local demo mode using Pillow to test deployment without API credits. It is not an AI model and must not be presented as one.
- Bounded polling and basic failure handling so a known failed generation does not leave the UI waiting forever.

## Architecture

    Browser --> Streamlit :8501 --> FastAPI :8000 --> v1: direct provider call
                                      |           --> v2: BackgroundTasks
                                      +--> Redis --> RQ worker
                                              FastAPI and worker share /app/images

The browser connects to the published host ports. Streamlit calls http://backend:8000 using Docker service-name DNS. The worker and backend use redis://redis:6379/0. Redis holds queued jobs, not images. A named volume holds the JPEG outputs; the backend serves these to the client by ID.

| Endpoint | Initial response | Execution |
| --- | --- | --- |
| POST /images | HTTP 200 + PNG | Synchronous |
| POST /v2/images | HTTP 200 + img_id | FastAPI background task |
| POST /v3/images | HTTP 200 + img_id | RQ queue / separate worker |
| GET /images/{image_id} | HTTP 202 while pending; 200 + JPEG when ready | Retrieval |
| GET /health | HTTP 200 + mode and queue configuration | Connectivity |

The HTTP 200 on v2/v3 follows the teacher's image API, not the optional report tutorial's 202-on-POST convention. Known provider-credit failures return HTTP 402 with code insufficient_credits, including on asynchronous retrieval. Other known generation failures return 502. Unknown UUIDs still return 202 as in the starter; a production system could distinguish unknown, queued, running, failed, and expired jobs explicitly.

## Windows / VS Code

From the repository root:

```powershell
cd .\4-docker-compose\docker-lab
Copy-Item backend/.env.example backend/.env
docker version
docker compose version
```

Only copy the example on first setup; do not overwrite your real credentials. Stop Lab 3 first if its frontend is occupying 8501.

### 1. Run containers manually (required)

```powershell
docker network create image-lab
docker build -t backend-img-generator ./backend
docker run -d --name backend --network image-lab --env-file ./backend/.env -p 8000:8000 backend-img-generator
docker build -t frontend-img-generator ./frontend
docker run -d --name frontend --network image-lab -e API_URL=http://backend:8000 -p 8501:8501 frontend-img-generator
docker ps
docker network inspect image-lab
docker exec frontend printenv API_URL
docker exec frontend python -c "import os,requests; r=requests.get(os.environ['API_URL']+'/openapi.json',timeout=10); print(r.status_code); r.raise_for_status()"
docker exec frontend python smoke_test.py --basic
```

Wait until the backend is listening before running the final two checks; use docker logs backend if needed. If the network already exists, reuse it. Open http://localhost:8501 to test v1 and v2. Save evidence, then remove the manual containers:

```powershell
docker rm -f frontend backend
```

### 2. Run Compose (required)

```powershell
docker compose -f compose.basic.yml up -d --build
docker compose -f compose.basic.yml ps
docker compose -f compose.basic.yml exec -T frontend python smoke_test.py --basic
docker compose -f compose.basic.yml down
```

### 3. Full stack with Redis (optional extension)

```powershell
docker compose up -d --build
docker compose ps
docker compose exec redis redis-cli ping
docker compose exec -T frontend python smoke_test.py
docker compose logs --tail=80 worker
```

Expected: PONG, successful HTTP checks, three distinct queued job IDs, then JPEG responses retrieved using those IDs. The initial local run passed these checks; see the recorded results below.

Frontend: http://localhost:8501 — Swagger: http://localhost:8000/docs — Health: http://localhost:8000/health.

### 4. Real Stable Diffusion generation

Edit backend/.env locally:

```ini
IMAGE_MODE=stability
STABILITY_KEY=YOUR_AUTHORIZED_KEY
```

```powershell
docker compose up -d --force-recreate backend worker
```

The provider adapter follows the supplied stability-sdk/gRPC implementation. Real generation depends on current provider availability, authorized credentials and credits. No OpenAI key is needed because GPT profanity validation was disabled in the course starter. Never commit or screenshot credentials. The smoke test refuses paid calls unless explicitly passed --allow-paid; the full run creates five images. Start with one manual real request in the UI.

### 5. Optional scaling

```powershell
docker compose up -d --scale worker=2
docker compose ps
docker compose exec -T frontend python smoke_test.py
docker compose logs --tail=100 worker
docker compose up -d --scale worker=1
docker compose down
```

More workers allow more simultaneous jobs, but do not inherently make one image faster. Completion order may differ from submission order. In the UI, the comparison runs sequentially; the smoke test submits three v3 jobs before polling any. Use actual measured output rather than inventing benchmark numbers.

## Local validation — 29 November 2026

Tested on Windows / Docker Desktop (Linux containers), in demo mode with a deliberate two-second generation delay.

| Check | Result |
| --- | --- |
| Manually started containers / internal networking | HTTP 200; PASS |
| Basic Compose / v1 and v2 | PASS |
| Full Compose / all four services | Running; backend and Redis healthy |
| Redis ping | PONG |
| Three queued jobs | Three distinct IDs, each retrieved as JPEG (HTTP 200); worker Job OK |
| Empty prompt | HTTP 422 |
| Stability AI live request | Provider reached; insufficient organization balance, no real image returned |

### Client-observed UI timings (one run, same Alpine railway brief)

| Mode | API response (s) | Image ready (s) |
| --- | ---: | ---: |
| v1 / direct | 2.016 | 2.050 |
| v2 / BackgroundTasks | 0.004 | 2.031 |
| v3 / Redis + RQ | 0.045 | 2.580 |

The asynchronous modes returned an ID well before image completion. Redis adds a separate queue and worker, so a single task is not necessarily faster. Polling, HTTP and queue overhead are included. These are illustrative single-run measurements, not statistically representative benchmarks or real model inference timings. The complete Compose smoke run returned v3 IDs in 0.042, 0.006 and 0.006 seconds; the worker processed all three in sequence, approximately two seconds each.

Build caching was also observed: the first backend build took about 499 seconds on a slow connection; the subsequent full Compose build reused cached layers and took about 5.2 seconds. This is a cache comparison, not a controlled pip-versus-uv benchmark.

### Provider limitation and final UI

The course Stability AI API returned gRPC RESOURCE_EXHAUSTED with insufficient balance. This is an external funding limitation, not a failed Docker network. The final implementation maps this particular error to a structured HTTP 402 and displays "Spare some credits, sir?" in the studio. The same failure is recorded for v2/v3 and returned during polling; the UI skips remaining requests after the credit failure. No demo image is silently substituted for a failed real generation. Rate limits without balance-related details are not classified as insufficient credits.

The revised backend and UI were tested locally on 29 November 2026. A live v1 request displayed the custom HTTP 402 credit message in Streamlit. All three offline regression tests passed, including the shared asynchronous failure record and retrieval logic. After returning to demo mode, the complete four-service smoke test passed again.

| Final regression check | Observed result |
| --- | --- |
| Offline error handling tests | 3/3 passed in 0.049 s |
| Live v1 request with depleted provider balance | Custom HTTP 402 credit message displayed |
| Smoke test in live mode without explicit paid opt-in | Correctly refused requests |
| Container networking | HTTP 200 |
| v1 / synchronous | HTTP 200, 2.199 s |
| v2 / BackgroundTasks | HTTP 200, 0.004 s; JPEG retrieved after 5 pending responses |
| v3 / Redis + RQ | Three IDs returned in 0.028, 0.007 and 0.007 s |
| v3 / retrieval | All three JPEGs returned HTTP 200 |
| Empty prompt | HTTP 422 |
| Full smoke test | PASS |

A small sidebar rendering issue observed during that run was fixed afterward (explicit if/else instead of a bare conditional expression interpreted by Streamlit magic). That cosmetic change still needs a browser refresh and local rebuild to confirm. Real AI image generation remains blocked by provider funding.

To reproduce the regression tests:

```powershell
docker compose exec -T backend python -m unittest test_errors -v
docker compose exec -T frontend python smoke_test.py
```

The smoke test defaults to demo only. To switch back to demo, edit backend/.env, set IMAGE_MODE=demo and recreate backend and worker. To stop the stack without deleting volumes: docker compose down.

## Evidence checklist

1. Manual Docker network inspection and the frontend-to-backend HTTP 200.
2. Basic Compose: both running services and successful v1/v2 tests.
3. Full Compose: four services, Redis PONG and worker logs.
4. UI comparison with the same prompt, plus recorded response/total times and job IDs.
5. The smoke test's three v3 IDs and subsequent GET responses.
6. Real AI-generated image when funded credentials become available (currently blocked).

Do not submit secrets. Recorded measurements above come from actual local runs. Screenshots may be attached separately; no successful live AI image is claimed.

## Source and scope

Starter: https://github.com/fhtw-dsc-inf/sdc-4-docker-compose (lab-assignments.ipynb and optional-lab-redis/redis-introduction.ipynb). The original assignment notebook is retained here. The original course Stability SDK adapter is reused; the UI, orchestration, demo and smoke checks are adaptations. Both Dockerfiles use the course's complementary uv Docker tutorial (version 0.9.2), with uv pip install --system and the same requirements.txt interface. No new ML models, databases beyond Redis, cloud deployment, or orchestration systems were introduced.

## Troubleshooting dependency downloads

If pip fails with a JSONDecodeError or SSL unexpected EOF while fetching the PyPI index, the package metadata may have arrived incomplete. Both Dockerfiles now use the pinned uv installer with a longer HTTP timeout, retries and a BuildKit download cache. HTTPS verification remains enabled. Rebuild after pulling the branch; no need to recreate the manual network if it already exists. If downloads still fail, retry on a stable connection (or another network). Stop after a failed build rather than trying to run a missing local image.

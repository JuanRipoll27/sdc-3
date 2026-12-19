# BallSpot

**Solution Deployment & Communication — Lab 5**  
Juan Ignacio Ripoll · FH Technikum Wien

BallSpot is a small web application that locates sports balls in photographs. I chose football as the starting point, but the model can also detect balls from other sports, such as basketball. Upload a photo and the app draws a bounding box around every ball it detects, along with a confidence score.

![Football example — the detected ball is marked in yellow](example.jpg)

## 1. Running the application

**Requirements:** Docker Desktop running with Linux containers, Docker Compose v2 and an internet connection for the first build. No local Python installation, GPU or API key is required. The model server uses the Linux amd64 image of TensorFlow Serving.

From the root of the repository, open a terminal and run:

```bash
cd 5-ballspot
docker compose up -d --build --wait
```

The first build downloads the Docker images, Python dependencies and the pretrained model (the model archive is approximately 330 MiB). Compose waits until the backend can reach the loaded model and Streamlit is healthy.

Once the containers are running, open the following URLs.

| Service | Address |
| --- | --- |
| BallSpot frontend | [http://localhost:8505](http://localhost:8505) |
| FastAPI interactive documentation | [http://localhost:8005/docs](http://localhost:8005/docs) |
| Backend health check | [http://localhost:8005/health](http://localhost:8005/health) |

The frontend starts with a football example. Select another example or upload a JPG, PNG or WebP image (maximum 10 MB and 25 megapixels). Detection runs automatically. Adjust the confidence slider, switch to the original photo or download the annotated image.

## 2. Application architecture

The project uses the three technologies covered in the Labs: Docker Compose, Streamlit and FastAPI, with TensorFlow Serving handling model inference.

```mermaid
flowchart LR
    A["Streamlit frontend"] -->|"Image upload / HTTP"| B["FastAPI backend"]
    B -->|"RGB tensor / JSON"| C["TensorFlow Serving"]
    C -->|"Classes, boxes, scores"| B
    B -->|"Ball coordinates and scores"| A
```

| Container | Responsibility | Container port |
| --- | --- | --- |
| `frontend` | Image upload, confidence slider, drawing bounding boxes and exporting the result | 8501 |
| `backend` | Image validation, preprocessing, REST communication and filtering predictions | 8000 |
| `model-server` | Loading the pretrained SavedModel and running inference | 8501 (REST) |

Docker Compose connects all three containers on a shared network. The frontend calls `http://backend:8000`, and the backend calls `http://model-server:8501/v1/models/ball:predict`. TensorFlow Serving does not need a published host port. Only the frontend and backend are accessible from the host, using ports 8505 and 8005 respectively.

## 3. Model and image processing

I used the pretrained [CenterNet ResNet101 V1 FPN 512 × 512 model](https://github.com/tensorflow/models/blob/master/research/object_detection/g3doc/tf2_detection_zoo.md) from the TensorFlow 2 Object Detection Model Zoo. CenterNet predicts the centers and bounding boxes of objects. The model was trained on COCO, which includes the category [sports ball (ID 37)](https://github.com/tensorflow/models/blob/master/research/object_detection/data/mscoco_label_map.pbtxt).

The model-server Dockerfile downloads the official archive during the build, verifies its SHA-256 checksum and copies the SavedModel into `/models/ball/1/`. The number 1 is the version directory used by TensorFlow Serving. The final image uses `tensorflow/serving:2.18.0`.

For each uploaded photograph:

1. FastAPI checks the image format and size, applies EXIF orientation and converts it to RGB.
2. Pillow resizes the image to fit inside 512 × 512 pixels while preserving its aspect ratio.
3. NumPy converts the image into an array, and the backend sends a batch of one image as JSON to the TensorFlow Serving REST endpoint.
4. The model returns `detection_classes`, `detection_scores`, `detection_boxes` and `num_detections`. FastAPI keeps class 37 and applies the requested confidence threshold.
5. The normalized bounding box coordinates returned by the model are converted to pixel coordinates on the original image, in the order `[left, top, right, bottom]`.
6. Streamlit draws the rectangle and the detection score on the original photo using Pillow. It retains the latest prediction in the session, so moving the confidence slider or showing the original image does not run inference again.

The frontend retrieves detections from a score of 0.10 upwards, then displays only those meeting the selected slider value (40% by default). This keeps the interaction responsive without repeatedly calling the model.

## 4. Backend API

The interactive Swagger documentation is available at [http://localhost:8005/docs](http://localhost:8005/docs). The backend provides two endpoints.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/health` | Reports ready only when TensorFlow Serving has loaded the model |
| POST | `/predict` | Accepts a multipart image upload in the field `file` and an optional `threshold` query parameter (default 0.40, allowed range 0.10–1.00) |

From the `5-ballspot` directory, a direct API request can be made with the included example image.

```bash
curl -X POST -F "file=@frontend/static/football.jpg" "http://localhost:8005/predict?threshold=0.4"
```

On Windows PowerShell, use `curl.exe` instead of `curl`.

A successful response has this structure (example values from the football photo, score rounded for readability):

```json
{
  "width": 3129,
  "height": 2235,
  "detections": [
    {
      "score": 0.827,
      "box": [217, 1449, 497, 1732]
    }
  ],
  "elapsed_ms": 1502
}
```

`elapsed_ms` is the backend processing time, including the inference request. An image without a qualifying ball returns HTTP 200 with an empty `detections` list. Corrupt or unsupported images return 415, oversized images return 413 and invalid parameters return 422. If model serving is unavailable or fails, the backend sends an appropriate error response.

## 5. Testing

The application was successfully launched locally using Docker Compose. The following integration tests were also exercised against the real TensorFlow Serving model and backend during development.

With the containers running, execute:

```bash
docker compose exec -T frontend python smoke_test.py
```

The script uses Python's built-in unittest module and the bundled sample photos. It sends HTTP requests through FastAPI to the model server.

| Test | Expected behavior |
| --- | --- |
| `test_ready` | Model available, HTTP 200 |
| `test_locations` | One ball in each football and basketball sample, with a box around its approximate center |
| `test_empty_pitch` | No detections at 40% confidence |
| `test_higher_threshold` | No detections on the football sample at 99% confidence |
| `test_invalid_upload` | HTTP 415 for a corrupt image |

The development run passed all five tests (`Ran 5 tests`, `OK`). Results of the sample detection checks at the default 40% threshold:

| Photo | Detected balls | Highest score |
| --- | ---: | ---: |
| Football | 1 | 83% |
| Basketball | 1 | 67% |
| Empty pitch | 0 | — |

The upload, threshold control, original image toggle and annotated image download were also checked through the web interface. These scores describe individual detections, so they should not be interpreted as overall model accuracy.

## 6. Project structure

```text
5-ballspot/
├── docker-compose.yml
├── README.md
├── example.jpg
├── model-server/
│   └── Dockerfile
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── main.py
└── frontend/
    ├── Dockerfile
    ├── requirements.txt
    ├── app.py
    ├── style.css
    ├── smoke_test.py
    ├── .streamlit/config.toml
    └── static/ (sample photos)
```

## 7. Limitations

The model detects the generic sports ball category and cannot determine which sport is being played. Small, distant, blurry or partially hidden balls may be missed. Lowering the threshold can reveal weaker detections, but may also introduce false positives (for example, the empty pitch produced a weak 12% detection during testing). BallSpot works on still images and uses a pretrained model without additional training.

## 8. Troubleshooting and shutdown

All commands should be executed in the `5-ballspot` directory, where the Compose file is located.

```bash
docker compose ps -a
docker compose logs --tail=60 model-server backend frontend
```

If Docker reports that it cannot find a configuration file, check the working directory. If it cannot connect to the Docker engine, start Docker Desktop and wait for it to be ready. If a port is already in use, stop the conflicting container or change the corresponding host port in `docker-compose.yml`.

To stop the application and remove its containers and network:

```bash
docker compose down
```

## 9. References

- [TensorFlow Object Detection Model Zoo](https://github.com/tensorflow/models/blob/master/research/object_detection/g3doc/tf2_detection_zoo.md)
- [TensorFlow Serving REST API](https://www.tensorflow.org/tfx/serving/api_rest)
- [Docker Compose](https://docs.docker.com/compose/)
- [FastAPI](https://fastapi.tiangolo.com/) and [Streamlit](https://docs.streamlit.io/)

Sample photographs:

- [Soccer match](https://commons.wikimedia.org/wiki/File:Soccer_match_(15102366179).jpg) by Airman 1st Class Chase Cannon, U.S. Air Force, public domain. The README preview adds the predicted bounding box and score.
- [Boise State vs. Air Force](https://commons.wikimedia.org/wiki/File:Boise_State_vs._Air_Force_(49424539433).jpg) by Trang Le, U.S. Air Force, public domain.
- [Empty football field in Geneva](https://commons.wikimedia.org/wiki/File:Empty_football_field_in_Sunday.Covid-19_times.jpg) by AfricanadeCuba, [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The original file is included unchanged.

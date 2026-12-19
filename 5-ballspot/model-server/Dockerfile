# syntax=docker/dockerfile:1
FROM python:3.12-slim AS download
ARG MODEL=centernet_resnet101_v1_fpn_512x512_coco17_tpu-8
ADD --checksum=sha256:3b4269f81b8e89398a51902e4e834f2f2dc8499ebce8f669414f3e4ac3fa44d1 \
    https://storage.googleapis.com/download.tensorflow.org/models/object_detection/tf2/20200711/${MODEL}.tar.gz /tmp/model.tar.gz
RUN mkdir /export && tar -xzf /tmp/model.tar.gz -C /export --strip-components=2 "${MODEL}/saved_model/"

# TensorFlow Serving expects a numbered version directory.
FROM tensorflow/serving:2.18.0
COPY --from=download /export/ /models/ball/1/

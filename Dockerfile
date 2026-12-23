FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM livekit/livekit-server:v1.14.1 AS livekit

# Cuts characters out of their pictures: anime-segmentation, ISNet, Apache-2.0
FROM python:3.13-slim AS model
ADD --checksum=sha256:f15622d853e8260172812b657053460e20806f04b9e05147d49af7bed31a6e99 https://huggingface.co/skytnt/anime-seg/resolve/main/isnetis.onnx /isnetis.onnx

FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOST=0.0.0.0 NODE_IP=127.0.0.1 DATA_DIR=/data ENV_FILE=/data/.env MODELS_DIR=/srv/models \
    MALLOC_ARENA_MAX=2 MALLOC_TRIM_THRESHOLD_=131072
WORKDIR /srv
COPY --from=livekit /livekit-server /usr/local/bin/livekit-server
COPY --from=model --chmod=644 /isnetis.onnx models/isnetis.onnx
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY app/ app/
COPY seed/ seed/
COPY --from=web /web/dist web/dist
VOLUME /data
CMD ["python", "-m", "app"]

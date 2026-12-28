FROM python:3.12-slim-bookworm

ARG PV_EDGE_MANAGER_VERSION=v1.0.0
ARG PV_EDGE_MANAGER_RELEASE_TAG=
ARG PV_EDGE_MANAGER_BUILD_LABEL=v1.0.0-docker
ARG PV_EDGE_MANAGER_BUILD_COMMIT=
ARG PV_EDGE_MANAGER_BUILD_TIME=

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PV_EDGE_MANAGER_VERSION=${PV_EDGE_MANAGER_VERSION} \
    PV_EDGE_MANAGER_RELEASE_TAG=${PV_EDGE_MANAGER_RELEASE_TAG} \
    PV_EDGE_MANAGER_BUILD_LABEL=${PV_EDGE_MANAGER_BUILD_LABEL} \
    PV_EDGE_MANAGER_BUILD_COMMIT=${PV_EDGE_MANAGER_BUILD_COMMIT} \
    PV_EDGE_MANAGER_BUILD_TIME=${PV_EDGE_MANAGER_BUILD_TIME}

WORKDIR /app/backend

RUN apt-get update \
    && apt-get install -y --no-install-recommends git iproute2 ca-certificates network-manager \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

COPY backend/ ./

RUN printf 'PV_EDGE_MANAGER_VERSION=%s\nPV_EDGE_MANAGER_RELEASE_TAG=%s\nPV_EDGE_MANAGER_BUILD_LABEL=%s\nPV_EDGE_MANAGER_BUILD_COMMIT=%s\nPV_EDGE_MANAGER_BUILD_TIME=%s\n' \
    "$PV_EDGE_MANAGER_VERSION" \
    "$PV_EDGE_MANAGER_RELEASE_TAG" \
    "$PV_EDGE_MANAGER_BUILD_LABEL" \
    "$PV_EDGE_MANAGER_BUILD_COMMIT" \
    "$PV_EDGE_MANAGER_BUILD_TIME" \
    > /app/backend/.pv-guardian-build.env

EXPOSE 8000 10502 15020

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3).read()" || exit 1

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

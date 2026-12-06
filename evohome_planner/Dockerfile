# Home Assistant base image with Python (Alpine). Pinned; update on purpose.
FROM ghcr.io/home-assistant/base-python:3.14-alpine3.24-2026.11.1

ARG BUILD_ARCH
ARG BUILD_VERSION

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY planner ./planner

# Run Python directly instead of the base image's S6 init: simpler, and the
# Supervisor token arrives as a normal environment variable.
ENTRYPOINT ["python3", "-m", "planner"]

LABEL \
    io.hass.type="app" \
    io.hass.version="${BUILD_VERSION}" \
    io.hass.arch="${BUILD_ARCH}"

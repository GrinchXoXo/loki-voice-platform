# syntax=docker/dockerfile:1.7
# Build from the repo root:  docker build -f services/api/Dockerfile .
FROM python:3.15-slim AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /src
COPY libs/loki_common libs/loki_common
COPY services/api services/api
RUN python -m venv /venv && /venv/bin/pip install ./libs/loki_common "./services/api[aws]"

FROM python:3.15-slim
LABEL org.opencontainers.image.source="https://github.com/GrinchXoXo/loki-voice-platform" \
      org.opencontainers.image.description="Loki Voice Platform api"
RUN useradd --system --uid 10001 --no-create-home loki
COPY --from=build /venv /venv
COPY services/api /app
WORKDIR /app
ENV PATH=/venv/bin:$PATH PYTHONUNBUFFERED=1
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health').status==200 else 1)"
CMD ["uvicorn", "app.main:app_factory", "--factory", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]

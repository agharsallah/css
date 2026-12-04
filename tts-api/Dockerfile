# Production image. Piper (non-commercial voices) is opt-in at build time: --build-arg WITH_PIPER=true
# The shared css-config package (../config: locale codes) comes in through a named build context:
#   docker build --build-context repo-config=../config -t tts-api .
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app

ARG WITH_PIPER=false
# css-config is a path dependency ("../config" from /app), so it lives at /config.
COPY --from=repo-config pyproject.toml README.md locales.yaml glossary.yaml /config/
COPY --from=repo-config src /config/src
COPY pyproject.toml uv.lock ./
RUN if [ "$WITH_PIPER" = "true" ]; then uv sync --frozen --no-dev --extra piper --no-install-project; \
    else uv sync --frozen --no-dev --no-install-project; fi

COPY config ./config
COPY src ./src
RUN uv sync --frozen --no-dev $( [ "$WITH_PIPER" = "true" ] && echo --extra piper )

RUN useradd --create-home --uid 10001 app && mkdir -p /app/voices /app/audit && chown -R app /app
USER app
ENV TTS_APP_ENV=prod TTS_PIPER_VOICE_DIR=/app/voices TTS_AUDIT_LOG_PATH=
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz')"
CMD ["/app/.venv/bin/uvicorn", "--factory", "tts_api.main:app_factory", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8000"]

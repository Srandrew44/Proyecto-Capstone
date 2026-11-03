FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Usuario sin privilegios: el contenedor no corre como root.
RUN useradd --create-home --uid 1000 appuser

COPY requirements/ requirements/
RUN pip install -r requirements/dev.txt

COPY --chown=appuser:appuser . .
USER appuser

EXPOSE 8000

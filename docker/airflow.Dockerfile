# Airflow 3 with floodlens in its own venv (/opt/venv), so the two dependency sets never meet.
# Tasks find /opt/venv/bin/python first on PATH; the airflow CLI keeps its own interpreter.
FROM apache/airflow:3.4.1-python3.12

COPY --from=ghcr.io/astral-sh/uv:0.11.28 /uv /usr/local/bin/uv
USER root
RUN mkdir -p /opt/venv /opt/floodlens && chown airflow:0 /opt/venv /opt/floodlens
USER airflow

ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_LINK_MODE=copy UV_NO_CACHE=1
WORKDIR /opt/floodlens
COPY --chown=airflow:0 pyproject.toml uv.lock README.md ./
COPY --chown=airflow:0 src ./src
# SAR group from the lock. torch (and torchvision, pulled by smp) from the CPU index via
# --torch-backend: the locked CUDA build would add several GB for a GPU the container lacks.
RUN uv sync --frozen --no-dev --group sar \
 && uv pip install --python /opt/venv/bin/python --torch-backend cpu \
      torch==2.11.0 segmentation-models-pytorch==0.6.0

ENV PATH="/opt/venv/bin:${PATH}"
WORKDIR /opt/airflow

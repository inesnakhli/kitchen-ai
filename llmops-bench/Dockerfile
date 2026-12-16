FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 BENCH_CONFIG_DIR=/app/bench

COPY pyproject.toml ./
COPY src ./src
RUN pip install .
COPY bench ./bench

EXPOSE 9100
ENTRYPOINT ["llm-bench"]

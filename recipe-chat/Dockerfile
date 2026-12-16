FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1

COPY pyproject.toml ./
COPY src ./src
RUN pip install .

COPY data ./data
COPY eval ./eval

EXPOSE 8000
CMD ["uvicorn", "recipe_chat.api:app", "--host", "0.0.0.0", "--port", "8000"]

FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
COPY migrations ./migrations
COPY scripts/verificar_gemini.py ./scripts/verificar_gemini.py
RUN python -m pip install --no-cache-dir .
CMD ["python", "-m", "uvicorn", "src.api:app", "--host", "0.0.0.0", "--port", "8000"]

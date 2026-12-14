FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv
COPY pyproject.toml .
RUN pip install --upgrade pip && pip install ".[crew,autogen]"
COPY app ./app
COPY data ./data
COPY evals ./evals
RUN useradd -u 10001 -m ops && chown -R ops /srv
USER ops
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

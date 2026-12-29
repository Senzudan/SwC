FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends docker-cli && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/swc
COPY pyproject.toml ./
COPY src ./src
RUN python -m pip install --no-cache-dir .[test]
COPY tests ./tests
COPY data ./data
COPY tools ./tools
COPY static ./static

CMD ["python", "-m", "pytest", "-q"]

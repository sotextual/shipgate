# Shipgate in a container. Mount the folder with your suite at /work:
#   docker run --rm -v "$PWD:/work" shipgate validate suite.json
FROM python:3.12-slim

WORKDIR /src
COPY pyproject.toml README.md ./
COPY shipgate ./shipgate
RUN pip install --no-cache-dir ".[live,aws]" && rm -rf /src

# Runs as an ordinary user. A numeric ID lets Kubernetes check that it isn't root.
RUN useradd --uid 10001 --create-home shipgate \
    && mkdir /work && chown shipgate /work
USER 10001
WORKDIR /work
ENTRYPOINT ["shipgate"]
CMD ["--help"]

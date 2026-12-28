ARG PYTHON_IMAGE=docker.1ms.run/library/python:3.11-slim-bookworm
FROM ${PYTHON_IMAGE}

COPY service/docker-entrypoint.sh /docker-entrypoint.sh
COPY src/index.html /app/index.html
RUN chmod +x /docker-entrypoint.sh

EXPOSE 8080
ENTRYPOINT ["/docker-entrypoint.sh"]

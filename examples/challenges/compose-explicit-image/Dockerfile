FROM python:3.11-slim-bookworm

COPY service/docker-entrypoint.sh /docker-entrypoint.sh
COPY src/index.html /app/index.html
RUN chmod +x /docker-entrypoint.sh

EXPOSE 8080
ENTRYPOINT ["/docker-entrypoint.sh"]

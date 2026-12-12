FROM python:3.11-slim-bookworm

COPY docker-entrypoint.sh /docker-entrypoint.sh
COPY index.html /app/index.html
RUN chmod +x /docker-entrypoint.sh

EXPOSE 8080
ENTRYPOINT ["/docker-entrypoint.sh"]

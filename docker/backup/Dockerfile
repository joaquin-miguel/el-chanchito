# Lightweight PostgreSQL backup & verification image matching the server version exactly.
# Build context is `./docker/backup` so no unrelated repo files enter the context.
ARG POSTGRES_IMAGE_TAG=18.7-alpine
FROM postgres:${POSTGRES_IMAGE_TAG}

RUN apk add --no-cache curl tzdata su-exec \
    && mkdir -p /backups /scripts \
    && chown postgres:postgres /backups

ENV TZ=America/Argentina/Buenos_Aires

COPY entrypoint.sh /scripts/entrypoint.sh
COPY backup.sh /scripts/backup.sh
COPY restore.sh /scripts/restore.sh

RUN chmod 755 /scripts/entrypoint.sh /scripts/backup.sh /scripts/restore.sh

ENTRYPOINT ["/scripts/entrypoint.sh"]

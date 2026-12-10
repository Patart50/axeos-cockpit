# axeos-cockpit en conteneur (axeos D-016). Bibliothèque standard uniquement : rien à installer.
FROM python:3.13-slim

LABEL org.opencontainers.image.title="axeos-cockpit" \
      org.opencontainers.image.description="Cockpit local pour gérer les pools de vos mineurs AxeOS" \
      org.opencontainers.image.source="https://github.com/Patart50/axeos-cockpit" \
      org.opencontainers.image.licenses="AGPL-3.0-only"

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin cockpit \
 && mkdir -p /app /data && chown cockpit:cockpit /data

WORKDIR /app
COPY axeos_cockpit.py ./
COPY static ./static

USER cockpit
VOLUME ["/data"]
EXPOSE 8090

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD ["python", "-c", "import urllib.request as u; u.urlopen(u.Request('http://127.0.0.1:8090/', headers={'Host': '127.0.0.1:8090'}), timeout=4)"]

# Écoute sur toutes les interfaces DU CONTENEUR ; c'est la publication du port
# (docker-compose.yml : 127.0.0.1:8090) qui décide qui peut l'ouvrir.
# Pas de bouton « Arrêter » : on arrête le conteneur (docker compose down).
ENTRYPOINT ["python", "axeos_cockpit.py", "--host", "0.0.0.0", "--port", "8090", "--config", "/data/config.json", "--no-browser", "--no-shutdown"]

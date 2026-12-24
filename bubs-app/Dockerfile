# The Bubs app in a container: the web app and API on port 8765, data in the /data volume.
#   unzip bubs-app-<version>.zip && docker build -t bubs-app bubs-app/      (the release folder: it holds the skill)
#   docker run -d --name bubs -p 127.0.0.1:8765:8765 -v bubs-data:/data -e ANTHROPIC_API_KEY bubs-app
# Publish the port on 127.0.0.1 only: the app answers only to localhost, and every API call needs the token
# (docker exec bubs bubs-app token). With a local model, see compose.yaml (Ollama next to Bubs).
FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1 BUBS_HOME=/data BUBS_CONTAINER=1
WORKDIR /opt/bubs-app
COPY . .
RUN test -f bubs_core/skill/SKILL.md || { echo "Build from the unzipped release zip (bubs-app-<version>.zip): it carries the skill files the app needs." >&2; exit 1; }
RUN pip install --no-cache-dir ".[web]" && useradd --create-home --uid 10001 bubs \
    && mkdir -p /data && chown bubs /data && rm -rf /opt/bubs-app/tests
USER bubs
VOLUME ["/data"]
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8765/health', headers={'host': 'localhost'}), timeout=4).status == 200 else 1)"
CMD ["bubs-app", "serve", "--service"]

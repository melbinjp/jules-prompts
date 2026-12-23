# The lair service as a container: an unprivileged user owns /data (store, key, blobs); the config and
# TLS material are mounted read-only at /config. No git in the image unless WITH_GIT=1 (only software
# projects held as git URLs, a git roster source or a git anchor sink need it).
# Build from the kit root:  docker build -f deploy/Dockerfile -t lair:dev .
FROM python:3.12-slim AS base
ARG WITH_GIT=0
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 LAIR_PLATFORM=container PYTHONPATH=/opt/lair/lib
RUN if [ "$WITH_GIT" = 1 ]; then apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*; fi \
 && useradd --system --uid 10001 --home-dir /data --shell /usr/sbin/nologin lair \
 && install -d -o lair -g lair -m 0700 /data && install -d -m 0755 /config
COPY tool/requirements.linux.lock /opt/lair/requirements.lock
RUN python -m pip install -q --no-cache-dir --require-hashes --no-deps --only-binary :all: -r /opt/lair/requirements.lock
COPY tool/lair /opt/lair/lib/lair
USER lair
WORKDIR /data
VOLUME ["/data"]
EXPOSE 8443
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import json,ssl,urllib.request as u,sys; c=ssl._create_unverified_context(); cfg=json.load(open('/config/lair.json')); url=cfg['listen'].replace('0.0.0.0','127.0.0.1'); sys.exit(0 if json.load(u.urlopen(url+'/v1/health',context=c))['ok'] else 1)"
ENTRYPOINT ["python", "-m", "lair"]
CMD ["serve", "--config", "/config/lair.json"]

# Test image: the same runtime plus the test suite, run with no git on PATH.
FROM base AS test
USER root
RUN python -m pip install -q --no-cache-dir pytest==8.3.3
COPY tool /opt/lair/src
COPY harness /opt/lair/harness
RUN chown -R lair /opt/lair/src
USER lair
WORKDIR /opt/lair/src
ENTRYPOINT []
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_nogit_e2e.py", "tests/test_platform.py", "tests/test_remote.py"]

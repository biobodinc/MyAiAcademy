# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Biobodinc. Part of MyAI Academy.

# The account server, as a container. See docs/accounts.md for what it needs to run.
#
# Built from the repository root, not from this directory, because the lockfile that pins
# every version lives there:
#
#     docker build -f packages/myai-server/Dockerfile -t myai-server .
#
# The exclusions live in Dockerfile.dockerignore rather than in a .dockerignore beside this
# file. A .dockerignore is only read from the root of the build context, which is the
# repository root here, so one in this directory would be silently ignored; BuildKit reads
# `<dockerfile>.dockerignore` instead, which keeps it next to the thing it belongs to.
#
# Two stages. The first turns the workspace lockfile into a hash-pinned requirements file and
# installs it; the second carries only the resulting virtualenv and the server's own source,
# so neither uv nor the lockfile nor the other packages' metadata ship to production.

FROM python:3.11-slim AS build

# Pinned, because "whatever uv is newest at build time" is a dependency too, and a resolver
# change is exactly the kind of thing that makes an image stop reproducing.
ARG UV_VERSION=0.9.9
RUN pip install --no-cache-dir "uv==${UV_VERSION}"

WORKDIR /src

# Only the metadata first, so a source edit does not invalidate the dependency layer. uv
# needs every workspace member's pyproject.toml to read the workspace, even the ones this
# package does not depend on.
COPY pyproject.toml uv.lock ./
COPY packages/myai-core/pyproject.toml packages/myai-core/
COPY packages/myai-cli/pyproject.toml packages/myai-cli/
COPY packages/myai-server/pyproject.toml packages/myai-server/

# --no-emit-workspace leaves the workspace's own packages out of the requirements file; this
# one is installed from source below, and myai-core is not a dependency of it.
RUN uv export --frozen --package myai-server --no-dev --no-emit-workspace -o /requirements.txt

RUN python -m venv /opt/venv
# --no-deps because the exported file is already the complete, resolved set. Letting pip
# resolve again would quietly allow a version the lockfile does not name.
RUN /opt/venv/bin/pip install --no-cache-dir --no-deps -r /requirements.txt

COPY packages/myai-server/ packages/myai-server/
RUN /opt/venv/bin/pip install --no-cache-dir --no-deps ./packages/myai-server


FROM python:3.11-slim AS runtime

# Not root. The server reads no files and writes none, so it has no business being able to.
RUN useradd --create-home --uid 10001 myai
COPY --from=build /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
USER myai

EXPOSE 8000

# `--factory` because `create_app` is a function, not a module-level app object: it has to be
# called so that the settings are read at start-up rather than at import.
#
# `--proxy-headers` with `--forwarded-allow-ips` is what makes the audit log's IP address
# mean anything behind a load balancer. The default here trusts the immediate peer, which is
# right when the platform's own proxy is the only thing that can reach this port; set it to
# the proxy's address if anything else can. `deps.client_ip` explains why the header is not
# read unless this is configured.
ENV FORWARDED_ALLOW_IPS="*"
CMD ["sh", "-c", "exec uvicorn --factory myai_server.app:create_app \
  --host 0.0.0.0 --port ${PORT:-8000} \
  --proxy-headers --forwarded-allow-ips \"${FORWARDED_ALLOW_IPS}\""]

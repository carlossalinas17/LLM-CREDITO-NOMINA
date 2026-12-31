# check=skip=CopyIgnoredFile
# That check takes `app` as excluded, because `.dockerignore` names only some of its files.
#
# The public demo: the page, its data and the recorded replies. It has no provider and no key.
# docker build --platform linux/amd64 --build-arg COMMIT=$(git rev-parse HEAD) -t nomina-demo .
FROM python:3.12.16-slim-trixie@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76 AS base
WORKDIR /app

FROM base AS build
# The version of uv is the one of the CI workflow.
COPY --from=ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f /uv /usr/local/bin/uv
ENV UV_PYTHON=/usr/local/bin/python UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1
COPY pyproject.toml uv.lock ./
RUN UV_PROJECT_ENVIRONMENT=/opt/venv uv sync --locked --no-default-groups
COPY app app
COPY eval eval
# Git ignores the sample receipts, so they are generated here, with an environment that stays here.
RUN uv run --isolated --locked --no-default-groups --group eval python -m eval corpus

FROM base
# Lambda starts it beside the server and it turns each event into a request. Elsewhere it does nothing.
COPY --from=public.ecr.aws/awsguru/aws-lambda-adapter:1.1.0@sha256:17cfd08eff1dfea3f6a9a1e9c65fdac80aa4919b6085e746615530f43f57d2f1 /lambda-adapter /opt/extensions/lambda-adapter
COPY --from=build /opt/venv /opt/venv
COPY --from=build /app/data/synthetic/corpus data/synthetic/corpus
COPY data data
COPY app app
ARG COMMIT
# The file system is read-only on Lambda, so the bytecode is written now.
RUN python -m compileall -q app && echo "$COMMIT" > COMMIT
ENV PATH=/opt/venv/bin:$PATH
USER nobody
EXPOSE 8080
CMD ["uvicorn", "app.api.public:app", "--host", "0.0.0.0", "--port", "8080", "--no-access-log", "--workers", "1"]

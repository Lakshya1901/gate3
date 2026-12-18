# syntax=docker/dockerfile:1
FROM ghcr.io/astral-sh/uv:0.11.24 AS uv
FROM public.ecr.aws/lambda/python:3.12
RUN --mount=type=bind,source=.,target=/build,readonly \
    --mount=type=bind,from=uv,source=/uv,target=/usr/local/bin/uv \
    --mount=type=secret,id=proxy_ca \
    --mount=type=tmpfs,target=/tmp \
    if [ -f /run/secrets/proxy_ca ]; then export SSL_CERT_FILE=/run/secrets/proxy_ca; fi \
    && cd /build \
    && uv export --locked --no-dev --no-emit-project --format requirements-txt -o /tmp/requirements.txt \
    && uv pip install --no-cache --target "${LAMBDA_TASK_ROOT}" -r /tmp/requirements.txt \
    && cp -R backend/gate3 backend/data "${LAMBDA_TASK_ROOT}" \
    && rm /tmp/requirements.txt \
    && cd "${LAMBDA_TASK_ROOT}" \
    && PYTHONDONTWRITEBYTECODE=1 python3.12 -c 'from gate3.aws import handler; from gate3.api import recorded_replays; from ortools.sat.python import cp_model; assert len(recorded_replays()) == 4; print("Lambda imports and replay assets verified")'
CMD ["gate3.aws.handler"]

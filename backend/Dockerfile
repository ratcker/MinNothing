FROM python:3.12-slim AS build
WORKDIR /build
COPY pyproject.toml ./
COPY minnothing/ minnothing/
RUN pip install --no-cache-dir --no-compile --target=/app .

FROM python:3.12-slim
ARG APP_UID=10001
ARG APP_GID=10001
WORKDIR /app
RUN groupadd --gid "${APP_GID}" app \
    && useradd --uid "${APP_UID}" --gid "${APP_GID}" --no-create-home --shell /usr/sbin/nologin app
COPY --from=build /app ./
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER ${APP_UID}:${APP_GID}
EXPOSE 8000
CMD ["python", "-m", "minnothing.app"]

FROM python:3.12-slim AS build
WORKDIR /build
COPY pyproject.toml ./
COPY minnothing/ minnothing/
RUN pip install --no-cache-dir --no-compile --target=/app .

FROM python:3.12-slim
WORKDIR /app
COPY --from=build /app ./
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "minnothing.app"]

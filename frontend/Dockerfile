FROM node:22-alpine AS builder

WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm install --no-audit --no-fund
COPY index.html ./
COPY src ./src
RUN npm run build

FROM caddy:2-alpine AS runtime

ARG APP_UID=10001
ARG APP_GID=10001

RUN addgroup -S -g "${APP_GID}" app \
    && adduser -S -D -H -u "${APP_UID}" -G app app \
    && setcap -r /usr/bin/caddy \
    && install -d -o "${APP_UID}" -g "${APP_GID}" /config/caddy /data/caddy

COPY --chown=${APP_UID}:${APP_GID} Caddyfile /etc/caddy/Caddyfile
COPY --chown=${APP_UID}:${APP_GID} --from=builder /app/dist/ /srv/

USER ${APP_UID}:${APP_GID}

EXPOSE 80

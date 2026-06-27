# Build the SPA, then serve it with nginx.
FROM node:20-bookworm-slim AS build
WORKDIR /app

# Vite reads frontend/.env.production during `npm run build`.
# Optional compose build.args override those values (see docker-compose.yml).
# Do not set VITE_* defaults here — empty ENV would override .env.production.

COPY package.json package-lock.json* ./
RUN npm install --no-audit --no-fund
COPY . .
RUN npm run build

FROM nginx:1.27-alpine AS runtime
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=15s --timeout=3s --retries=5 \
  CMD wget -qO- http://localhost/ >/dev/null 2>&1 || exit 1

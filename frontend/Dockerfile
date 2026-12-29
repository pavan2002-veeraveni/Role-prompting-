# syntax=docker/dockerfile:1.7

ARG NODE_VERSION=20

# -----------------------------------------------------------------------------
# Dependencies stage
# -----------------------------------------------------------------------------
FROM node:${NODE_VERSION}-alpine AS deps

WORKDIR /app
COPY package.json package-lock.json* ./
RUN if [ -f package-lock.json ]; then \
      npm ci --no-audit --no-fund; \
    else \
      npm install --no-audit --no-fund; \
    fi

# -----------------------------------------------------------------------------
# Dev stage: Vite HMR server for local development
# Build with: docker build --target dev ./frontend
# -----------------------------------------------------------------------------
FROM deps AS dev

COPY . .
EXPOSE 5173
CMD ["npm", "run", "dev"]

# -----------------------------------------------------------------------------
# Builder stage: type-check and build static production bundle
# -----------------------------------------------------------------------------
FROM deps AS builder

ARG VITE_API_BASE_URL=/api/v1
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}

COPY . .
RUN npm run build

# -----------------------------------------------------------------------------
# Runtime stage: unprivileged Nginx serving static assets + /api proxy
# -----------------------------------------------------------------------------
FROM nginxinc/nginx-unprivileged:alpine AS runtime

USER root
RUN apk upgrade --no-cache
COPY --chown=nginx:nginx nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder --chown=nginx:nginx /app/dist /usr/share/nginx/html

USER nginx

EXPOSE 8080

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD wget -qO- http://127.0.0.1:8080/healthz >/dev/null 2>&1 || exit 1

CMD ["nginx", "-g", "daemon off;"]

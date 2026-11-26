# Faseeh frontend: Vite build served by nginx, with /api forwarded to the backend (same origin).
# On Zeabur: set the service Root Directory to "frontend" and the runtime variable BACKEND_URL to the
# backend service's private address (see docs/deployment.md). Keep VITE_API_BASE_URL at /api:
# sign-in cookies need the API on the same origin as the app.
FROM node:22-alpine AS build
WORKDIR /app
ARG VITE_API_BASE_URL=/api
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:alpine
ENV PORT=8080 BACKEND_URL=http://127.0.0.1:8000
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
EXPOSE 8080

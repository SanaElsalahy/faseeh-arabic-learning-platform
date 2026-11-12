# Faseeh frontend: Vite build served by nginx. On Zeabur set the service Root Directory to "frontend"
# and the build-time variable VITE_API_BASE_URL to the backend service URL.
FROM node:22-alpine AS build
WORKDIR /app
ARG VITE_API_BASE_URL=http://127.0.0.1:8000
ARG VITE_DEMO_LEARNER_ID=demo_student
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL VITE_DEMO_LEARNER_ID=$VITE_DEMO_LEARNER_ID
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:alpine
ENV PORT=8080
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
EXPOSE 8080

# Build the Mini App and serve it with nginx; /api is proxied to the backend.
FROM node:20-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
ARG VITE_API_URL=
ARG VITE_BOT_USERNAME=Qorbobo2027Bot
ENV VITE_API_URL=$VITE_API_URL \
    VITE_BOT_USERNAME=$VITE_BOT_USERNAME
RUN npm run build

FROM nginx:1.27-alpine
# The official image renders /etc/nginx/templates/*.template with envsubst at startup.
# PORT is set by hosting platforms (Railway); API_UPSTREAM points at the API service.
ENV PORT=80 \
    API_UPSTREAM=http://api:8000
COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80

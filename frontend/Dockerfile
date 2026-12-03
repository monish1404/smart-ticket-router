# Two-stage build:
# 1. "build" stage: use Node to turn our React code into plain HTML/CSS/JS files (npm run build).
# 2. final stage: a tiny nginx web server that only serves those files. Node isn't needed anymore.
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# The browser calls the API at this address. It's baked into the files at build time.
ARG VITE_API_URL=http://localhost:8000
ENV VITE_API_URL=$VITE_API_URL
RUN npm run build

FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80

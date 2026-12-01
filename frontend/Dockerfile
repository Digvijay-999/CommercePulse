# Two stages: Node builds the dashboard into static files, then a small nginx image serves them and forwards
# /api to the api service (nginx.conf). Only the second stage ends up in the final image.
FROM node:24.21.0-alpine3.24 AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# "/" = call the API on the page's own origin; nginx forwards it, so the browser needs no CORS.
ENV VITE_API_BASE_URL=/
RUN npm run build

FROM nginx:1.30.8-alpine3.24
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

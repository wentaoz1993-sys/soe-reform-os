# Build frontend/dist locally using the existing node_modules before building.
ARG SOE_FRONTEND_BASE=nginx:alpine
FROM ${SOE_FRONTEND_BASE}
COPY frontend/dist/ /usr/share/nginx/html/
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
